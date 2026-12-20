#!/usr/bin/env python3
"""Étape 3 : indexation de la base fusionnée.

Usage : index.py fusion.json txt_dir sortie_dir
Index produits (index.json) :
  personnes, lieux, matieres, institutions (institutions, associations, collectifs, groupes, journaux…),
  chronologie (siècle > décennie), table_analytique (index d'Eugène Thomas, repris tel quel et ventilé).
L'index des annotations est dynamique : il est construit dans Obsidian (étape 4).
"""
import json, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path

data = json.load(open(sys.argv[1], encoding="utf-8"))
recs = data["fiches"]
TXT = Path(sys.argv[2])
OUT = Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)

IDX = {k: defaultdict(set) for k in ("personnes", "lieux", "matieres", "institutions")}
ORIG = {k: {} for k in IDX}  # forme affichée
TA = []  # entrées de la table analytique


def key(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def add(kind, name, cote, src="auto"):
    name = re.sub(r"\s+", " ", name).strip(" ,;.:-–«»\"'")
    if len(name) < 3:
        return
    k = key(name)
    if not k:
        return
    IDX[kind][k].add(cote)
    # garder la forme la plus « riche » (accents, majuscules) comme libellé
    cur = ORIG[kind].get(k)
    if cur is None or (sum(c in "éèêàçôîû" for c in name) > sum(c in "éèêàçôîû" for c in cur)):
        ORIG[kind][k] = name


def text_of(r):
    parts = [r.get("intitule") or "", r.get("description") or ""]
    t = " ".join(p for p in parts if p)
    t = re.sub(r"\bSt[ée]s?\b\.?", "Société", t)
    t = re.sub(r"\bCie\b", "Compagnie", t)
    return t.replace("**", "")


PRENOM = r"[A-ZÉ][a-zéèëïç]+(?:-[A-ZÉ][a-zéèëïç]+)?"
# ------------------------------------------------------------------ table analytique (avant 1790)
anc = [r for r in recs if r["source"] == "anc"]


def covering(prefix, n, suffix=""):
    """cote la plus précise couvrant le numéro n dans la série prefix"""
    best = None
    for r in anc:
        c = r["cote"]
        m = re.match(r"^([A-I]{2}) (\d+)(bis|ter)?(?:-(\d+)(bis|ter)?)?$", c)
        if not m or m.group(1) != prefix:
            continue
        a = int(m.group(2)); b = int(m.group(4) or a)
        if m.group(4) is None and (m.group(3) or "") != suffix:
            if a == n and suffix and not m.group(3):
                pass
            continue
        if a <= n <= b:
            span = b - a
            if best is None or span < best[0]:
                best = (span, c)
    return best[1] if best else None


REF = re.compile(r"\b(AA|BB|CC|DD|EE|FF|GG|HH|II)\s?(\d+)(bis|ter)?(?:\s?(?:-|à)\s?(\d+)(bis|ter)?)?|(?<=[, ])(\d+)(bis|ter)?(?:\s?(?:-|à)\s?(\d+))?(?=[,.\s–]|$)")


def refs(body):
    out, pre = [], None
    for m in REF.finditer(body):
        if m.group(1):
            pre = m.group(1); a = int(m.group(2)); suf = m.group(3) or ""; b = int(m.group(4) or a)
        elif pre:
            a = int(m.group(6)); suf = m.group(7) or ""; b = int(m.group(8) or a)
        else:
            continue
        if b - a > 60:
            continue
        exact = f"{pre} {a}{suf}" + (f"-{b}" if b != a else "")
        if any(r["cote"] == exact for r in anc):
            out.append(exact)
        else:
            for n in range(a, b + 1):
                c = covering(pre, n, suf if a == b else "")
                if c:
                    out.append(c)
    return list(dict.fromkeys(out))


def parse_ta():
    f = TXT / "Répertoire archives communales antérieures à 1790_vSDL_20221028.txt"
    lines = f.read_text(encoding="utf-8").replace("\f", "\n").splitlines()
    start = max(i for i, l in enumerate(lines) if l.strip() == "Table Analytique")
    buf, entries, parent = [], [], None
    for l in lines[start + 1:]:
        if not l.strip() or re.match(r"^\s*-[A-Z]-\s*$", l) or re.match(r"^\s{30,}\d+\s*$", l):
            continue
        indent = len(l) - len(l.lstrip())
        if buf and indent == 0 and re.match(r"^[A-ZÉÈŒ][^:]{1,90}\s:\s", l) and re.search(r"(\d|bis|ter)\s*$", buf[-1]):
            entries.append((buf_indent, " ".join(buf)))
            buf = []
        if not buf:
            buf_indent = indent
        buf.append(l.strip())
        if l.rstrip().endswith("."):
            entries.append((buf_indent, " ".join(buf)))
            buf = []
    for indent, e in entries:
        m = re.match(r"^(.+?)\s:\s(.*)$", e)
        if m:
            term, body = m.group(1), m.group(2)
        else:
            m = re.match(r"^(.+?)\s((?:[A-I]{2})\s?\d.*|cf\..*|Voir.*)$", e)
            term, body = (m.group(1), m.group(2)) if m else (e.rstrip("."), "")
        if indent >= 4 and parent:
            full = f"{parent} — {term}"
        else:
            parent = term
            full = term
        cotes = refs(body)
        voir = re.findall(r"(?:cf\.|Voir)\s+([^–.;]+)", body)
        TA.append({"terme": full, "texte": body, "cotes": cotes, "voir": [v.strip() for v in voir], "principal": indent < 4})


parse_ta()

GEO = r"\((?:Hérault|Gard|Aude|Bouches-du-Rhône|Var|Tarn|Haute-Garonne|Pyrénées[- ]Orientales|Ardèche|Lozère|Aveyron|Drôme|Vaucluse|Gironde|Charente[- ]Inférieure|Isère|Rhône|Seine|Belgique|Espagne|Italie|Sardaigne|Algérie|Hollande|Angleterre|Suisse|Corse|Hérault\)?[^)]*)\)"
for e in TA:
    if not e["principal"]:
        continue
    term = e["terme"]
    for c in e["cotes"]:
        if re.search(GEO, term) or re.match(r"^(Cette|Sète|Frontignan|Agde|Montpellier|Narbonne|Béziers|Marseillan|Mèze|Balaruc|Bouzigues|Lunel|Nîmes|Toulouse|Marseille|Carcassonne|Pézenas|Gignac|Aiguesmortes|Aigues-Mortes|Paris|Lyon|Languedoc|Levant|Amérique)\b", term):
            pl = term.split(",")[0]
            pl = re.sub(r"\s*\((?:Hérault|Gard|Aude|Hérault\)?)\)", "", pl)
            add("lieux", re.sub(r"\s*:.*", "", pl), c, "TA")
        elif re.match(rf"^[A-ZÉ][\w'’\-éèêç]+(?: [A-ZÉ][\w'’\-éèêç]+)? \({PRENOM}(?: {PRENOM})?\)", term) or re.match(r"^[A-ZÉ]{3,}[A-ZÉ\- ]*(?:,|$)", term) or re.match(r"^[A-ZÉ][\w'’\-éèêç]+(?: \([^)]*\))? \[[^\]]+\]", term):
            nm = re.sub(r"\s*\[.*?\]", "", term).split(",")[0].strip()
            mm = re.match(r"^(.+?) \(([^,)]+)", nm)
            if mm:
                nm = f"{mm.group(1).upper()} {mm.group(2)}" if not re.search(r"l'abbé|le |la ", mm.group(2)) else f"{mm.group(1).upper()} ({mm.group(2)})"
            add("personnes", nm, c, "TA")


# ------------------------------------------------------------------ extraction automatique
# Lieux : gazetier de Sète et des environs + odonymes
LANDMARKS = {
    "Mont Saint-Clair": r"(?:Mont|Montagne|montagne)\s+(?:Saint|St)[- ]Clair|\bSaint[- ]Clair\b(?! [A-Z])",
    "Fort Saint-Pierre": r"Fort\s+(?:Saint|St)[- ]Pierre",
    "Fort Richelieu": r"Fort\s+Richelieu",
    "Môle Saint-Louis": r"M[ôo]le(?:\s+(?:Saint|St)[- ]Louis)?\b",
    "Phare Saint-Louis": r"Phare(?:\s+(?:Saint|St)[- ]Louis)?",
    "Château d'eau": r"Ch[âa]teau d'[Ee]au",
    "Théâtre Molière (Théâtre municipal)": r"Th[ée][âa]tre(?: Municipal| Molière| de Sète)?|Grand Th[ée][âa]tre",
    "Cimetière marin": r"Cimeti[èe]re [Mm]arin",
    "Cimetière Le Py": r"Cimeti[èe]re (?:du |Le )?Py",
    "La Corniche": r"\b[Cc]orniche\b",
    "Esplanade": r"\b[Ee]splanade\b",
    "Kiosque Franck": r"Kiosque Franck",
    "Pointe Courte": r"Pointe[- ]Courte",
    "La Peyrade": r"(?:La |la )?Peyrade",
    "Les Métairies": r"M[ée]tairies",
    "Étang de Thau": r"[ÉEé]tang de Thau|\bThau\b",
    "Lazaret": r"\bLazaret\b",
    "Brise-lames": r"Brise[- ]?[Ll]ames?",
    "Sémaphore": r"S[ée]maphore",
    "Gare": r"\b(?:la |La )?Gare\b",
    "Hôtel de ville": r"H[ôo]tel de [Vv]ille|Mairie de Sète",
    "Église Saint-Louis": r"[ÉE]glise (?:paroissiale )?(?:Saint|St)[- ]Louis|paroisse Saint[- ]Louis|décanale",
    "Église Saint-Joseph": r"[ÉE]glise (?:Saint|St)[- ]Joseph|paroisse Saint[- ]Joseph",
    "Chapelle Notre-Dame-de-la-Salette": r"Salette",
    "Quartier Haut": r"Quartier[- ]Haut",
    "Le Barrou": r"\bBarrou\b",
    "La Bordigue": r"Bordigue",
    "La Plagette": r"Plagette",
    "Maison de la Santé": r"Maison de la Sant[ée]",
    "Halles": r"\bHalles?\b(?! [a-z])",
    "Vieux port": r"[Vv]ieux[- ][Pp]ort",
    "Port de Sète": r"[Pp]ort de (?:Cette|Sète)|\b(?:le |du |au )[Pp]ort\b|[Bb]assin du [Pp]ort|[Aa]vant[- ][Pp]ort",
    "Canal royal": r"[Cc]anal [Rr]oyal|Cadre [Rr]oyal",
    "Canal de Sète": r"[Cc]anal (?:de (?:Cette|Sète)|maritime)",
    "Villeroy": r"Villeroy",
    "La Consigne": r"\bConsigne\b",
    "Tour des Pilotes": r"Tour (?:des|du) [Pp]ilotes?",
    "Montée des Arabes": r"[Mm]ont[ée]e des Arabes",
    "Le Stand": r"\bStand\b",
    "Île de Thau": r"[ÎI]le de Thau",
    "Lido": r"\bLido\b",
    "Plage de la Corniche": r"[Pp]lage de la Corniche",
}
COMMUNES = ["Frontignan", "Agde", "Marseillan", "Mèze", "Balaruc", "Bouzigues", "Montpellier", "Béziers", "Narbonne",
            "Carcassonne", "Toulouse", "Marseille", "Lunel", "Pézenas", "Paris", "Lyon", "Perpignan", "Nîmes",
            "Aigues-Mortes", "Gignac", "Toulon", "Alger", "Mireval", "Vic-la-Gardiole", "Poussan", "Gigean", "Loupian",
            "Castres", "Bordeaux", "Nice", "Lodève", "Lattes", "Palavas", "Arles", "Avignon", "Brest", "Rochefort"]
ODO = re.compile(r"\b((?:[Rr]ue|[Qq]uai|[Pp]lace|[Aa]venue|[Bb]oulevard|[Bb]d|[Cc]hemin|[Ii]mpasse|[Gg]rand[' ]?[Rr]ue|[Pp]romenade|[Pp]ont|[Pp]asserelle|[Jj]et[ée]e|[Dd]igue|[Mm]ont[ée]e|[Cc]ours|[Pp]lage|[Ss]quare|[Jj]ardin)\s+(?:de la |du |des |de l'|de l’|d'|d’|de |à la )?(?:(?:(?:Saint|St|Sainte|Ste)[- ])?[A-ZÉÈ][a-zéèêçëï'’]+(?:-[A-ZÉÈ][a-zéèêçëï'’]+)*(?:\s(?!(?:Rue|Quai|Place|Plage|Avenue|Boulevard|Pont|Hérault|Cette|Sète|Station|Vue|Le|La|Les|Propriétaire|Correspondance|Modification|Projet|Travaux)\b)(?:(?:de |du |des |de la |d')?[A-ZÉÈ][a-zéèêçëï'’]+(?:-[A-ZÉÈ][a-zéèêçëï'’]+)*)){0,2}|[A-ZÉ]\. ?[A-ZÉÈ][a-zéèêç]+))")
STOP_ODO = {"Place", "Pont", "Cours", "Jardin", "Plage", "Montée"}


def norm_place(s):
    # couper aux titres composés des cartes postales : « Quai de Bosc-Le Chantier »
    m = re.match(r"^(\S+(?: (?:de la|du|des|de l'|d'|de))? \S+(?: \S+)?)-([A-ZÉ].*)$", s)
    if m and len(m.group(1).split()) >= 3:
        s = m.group(1)
    s = re.sub(r"\bSt[- ]", "Saint-", s)
    s = re.sub(r"\bSte[- ]", "Sainte-", s)
    s = re.sub(r"\s+(?:et|de|du|la|des)$", "", s)
    s = s[0].upper() + s[1:]
    s = re.sub(r"^Bd\b", "Boulevard", s)
    return s


# Institutions, associations, collectifs, groupes, journaux
INST = [
    r"Conseil (?:municipal|général|d'arrondissement|de préfecture|du département|politique|de révision|d'État|de guerre)",
    r"Convention nationale", r"Comité (?:de Salut public|de surveillance|révolutionnaire|de législation|des fêtes|de sûreté générale)",
    r"Directoire (?:du département|du district)?", r"[Aa]dm(?:inistration|\.) du district", r"[Aa]dm(?:inistration|\.) du départ(?:ement|\.)",
    r"Garde nationale", r"[Ss]apeurs?[- ][Pp]ompiers", r"Bureau de (?:bienfaisance|charité|santé|Santé)", r"Bureau de Charité",
    r"[Hh][ôo]pital(?: Saint[- ]Charles| militaire| civil)?", r"Amirauté", r"[ÉE]tats (?:généraux|provinciaux de Languedoc|de Languedoc)",
    r"Chambre de [Cc]ommerce", r"Office (?:du|de) [Tt]ourisme", r"Croix[- ]Rouge", r"[ÉE]cole (?:navale|d'hydrographie|de la marine|Municipale des Beaux[- ]Arts|des Beaux[- ]Arts|Condorcet|[A-Z][\w\-]+(?: [A-Z][a-zé\-]+)?)",
    r"Collège(?: de Sète| Paul Valéry)?", r"Lycée(?: Paul Valéry| de garçons| de jeunes filles)?",
    r"(?:Soci[ée]t[ée]|Association|Amicale|Comit[ée]|Commission|Compagnie|Syndicat|Union|F[ée]d[ée]ration|Club|Cercle|Confr[ée]rie|Coop[ée]rative|Mutuelle|Fanfare|Harmonie|Chorale|Ligue|Office|Caisse|Prud'?homie)\s+(?:(?:des|de la|du|de l'|de l’|d'|de|pour la|pour le|nationale?|r[ée]gionale?|municipale?|sportive|nautique|générale)\s+)*[«\"]?\s?[A-ZÉ\w][\w'’\-éèêç]+(?:[ ](?:d[eu']|des|la|le|les|et|pour|en|[A-ZÉa-zé][a-zéèêç'’\-]+)){0,6}?(?=\s*[,.;:(»\"]|\s+\d|\s+-|\s+[A-ZÉ]{2,}|\s+(?:sans|représentée|par|lors|avec|sur|contre|d'une|d'un|Correspondance|correspondance|travaux|en cours)\b|$)",
    r"Soci[ée]t[ée] S\.A\.G\. [«\"]\s?LA CETTOISE\s?[»\"]|LA CETTOISE|La Cettoise|LA SÉTOISE|La Sétoise",
    r"Les Autobus Sétois", r"Midi[- ]Libre", r"La Marseillaise", r"L'Illustration", r"Pays de France", r"La Guerre documentée",
    r"Ordre de Picpus|religieux de l'ordre de Picpus", r"[Rr]eligieuses de Sainte[- ]Marie(?: d'Agde)?", r"Miséricorde",
    r"Pénitents (?:blancs|bleus|noirs)", r"[ÉE]glise [Rr]éformée", r"Compagnie Nationale d'Aménagement de la région du Bas-Rhône et du Languedoc",
    r"Grande Collecte", r"Escadre (?:de la Méditerranée|de Réserve de la Méditerranée)",
    r"\d+(?:e|ème|er) (?:[Rr]égiment|[Bb]ataillon)[\w ]*", r"[Bb]ataillon (?:des volontaires )?de l'Hérault",
]
INST_RX = re.compile("|".join(f"(?:{p})" for p in INST))

# Personnes
TITRES = r"(?:M\.|MM\.|Mme|Mmes|Mlle|Melle|Monsieur|Madame|Mademoiselle|Mgr|Me|Dr|abbé|capitaine|commandant|général|maréchal|amiral|colonel|lieutenant|préfet|maire|docteur|professeur|peintre|photographe)"
NOM_MAJ = r"[A-ZÉÈÀ][A-ZÉÈÀÇ'’\-]{2,}(?:[ -][A-ZÉÈÀ][A-ZÉÈÀÇ'’\-]{2,})?"
PRENOM = r"[A-ZÉ][a-zéèëïç]+(?:-[A-ZÉ][a-zéèëïç]+)?"
P1 = re.compile(rf"\b({PRENOM})\s({NOM_MAJ})\b")                    # Michel CAMBON
P2 = re.compile(rf"\b{TITRES}\s+(?:et\s+(?:M\.|Mme)\s+)?({NOM_MAJ})\b")    # M. CAMBON
P3 = re.compile(rf"\b([A-ZÉ][a-zéèêëç]+(?:[- ][A-ZÉ][a-zéèç]+)?)\s\(({PRENOM}(?:-{PRENOM})*)(?:[,)])")  # Cambacérès (Jean-Joseph-Régis, ...)
P4 = re.compile(rf"\b{TITRES}\s+(?:le |de )?({PRENOM}(?:[- ]{PRENOM})?\s(?:de |d')?[A-ZÉ][a-zéèêç]+(?:[- ][A-ZÉ][a-zéèç]+)?)")  # Monsieur Francis-Octave Balma
P5 = re.compile(r"(?:^|\)\.\s|\(id\)\.\s)([A-ZÉ][a-zéèêç]+(?:\s\([^)]{2,60}\))?)\s?:")  # 1A : « Pavée : lois »
NOT_PERSON = {"CETTE", "SÈTE", "SETE", "HÉRAULT", "HERAULT", "FRANCE", "COTE", "COMMUNICABILITÉ", "RESTREINTE", "SD", "LA", "LE",
              "LES", "DES", "DU", "DE", "ET", "CETTOISE", "SÉTOISE", "GYMNASTIQUE", "TIR", "N°", "AN", "II", "III", "IV", "VIII", "XX",
              "XIX", "XVIII", "XXI", "XXÈME", "SAG", "S.A.G.", "CNRS", "SNCF", "PTT", "EDF", "GDF", "RATP", "BRASSENS-GRANDE"}
NOT_PRENOM = {"Don", "Dons", "Fonds", "Plan", "Photo", "Carte", "Cliché", "Album", "Station", "Journal", "Revue", "Vue", "Hérault",
              "Société", "Collection", "Escale", "Saint", "Sainte", "Grand", "Grande", "Petit", "Le", "La", "Les", "Mes", "Fête", "Fêtes",
              "Etat", "État", "Lettre", "Lettres", "Programme", "Affiche", "Atlas", "Section", "Avenue", "Rue", "Quai", "Place", "Port",
              "Coup", "Entrée", "Chapelle", "Eglise", "Église", "Ecole", "École", "Maison", "Villa", "Hôtel", "Café", "Tournoi", "Tournois",
              "Concours", "Championnat", "Union", "Association", "Comité", "Amicale", "Cinquantenaire", "Centenaire", "Souvenir",
              "Monument", "Théâtre", "Tarn", "Gard", "Aude", "Belgique", "Espagne", "Italie", "Aveyron", "Lozère", "Ardèche", "Var", "Vaucluse", "Différent", "Statuaire", "Cofaz", "Civette", "Francon", "Portet", "Arraut", "Famille", "Ministre", "Propriétaire", "Fort", "Industrie", "Assurance", "Hérault", "Namur", "Lattre", "Montpellier", "France", "Grands", "Avenir", "Monseigneur", "Ville", "Pays", "Cartes", "Photographie", "Architecte", "Commandant", "Héritiers", "Exposition", "Reportages", "Copie", "Copies", "Registres", "Dossier", "Divers", "Joutes", "Bateaux"}
NOT_P3 = {"Hérault", "Gard", "Aude", "Belgique", "Espagne", "Cette", "Sète", "Paris", "Montpellier", "Agde"}


from collections import Counter as _C
VOCAB = _C(w for r in recs for w in re.findall(r"\b[a-zéèêëïçàâôû]{2,}\b", text_of(r)))
PRENOMS_OK = set("""pierre rose marin claire franck jean jacques louis marie paul michel andré henri victor germain martin laurent vincent
clément léon roger blanche aimé constant félix honoré just juste noël olive prosper désiré fidèle modeste sauveur""".split())


def ok_prenom(p):
    if p in NOT_PRENOM:
        return False
    parts = [x.lower() for x in p.split("-")]
    return all(x in PRENOMS_OK or VOCAB.get(x, 0) < 2 for x in parts)


def norm_person(nom, prenom=None):
    if prenom and not ok_prenom(prenom):
        return None
    nom = nom.strip().strip("-’'").upper()
    if re.fullmatch(r"[IVXLC]+", nom) or "CETTE" in nom or "SÈTE" in nom:
        return None
    if nom in NOT_PERSON or len(nom) < 3:
        return None
    return f"{nom} {prenom}" if prenom else nom


# Matières : vocabulaire contrôlé (inspiré du Thésaurus des archives locales)
MATIERES = {
    "Administration communale": r"[Dd]élibérations|[Cc]onseil municipal|arrêtés? (?:du [Mm]aire|municipaux)|[Mm]aire et (?:les )?consuls|[Cc]onsuls?\b",
    "Élections": r"[ÉEé]lections?|[ÉEé]lecteurs?|scrutin|électora",
    "État civil": r"[ÉE]tat civil|[Nn]aissances?|[Mm]ariages?|[Dd]écès|[Aa]ctes paroissiaux|[Bb]aptêmes|[Ss]épultures",
    "Naturalisations et étrangers": r"[Nn]aturalisations?|[ÉEé]trangers?|immigr",
    "Population, recensements": r"[Rr]ecensements?|[Dd]énombrements?|[Pp]opulation",
    "Fiscalité, impôts": r"[Ii]mp[ôo]ts?|[Cc]apitation|[Tt]ailles?\b|[Vv]ingtièmes|[Cc]ontrib(?:ution|\.)|[Pp]atentes?|[Mm]atrice cadastrale|[Oo]ctroi|[Ss]ubvention sur|[Dd]ixième|[Cc]ompoix",
    "Finances communales": r"[Cc]omptes? (?:des recettes|du trésorier)|[Rr]ecettes et dépenses|[Bb]udgets?|[Ee]mprunts?|[Cc]omptabilité|[Tt]résorier|[Rr]entes?",
    "Cadastre et propriété": r"[Cc]adastr|[Pp]ropriétaires?|[Pp]ropriétés",
    "Biens communaux, travaux publics": r"[Tt]ravaux|[Rr]éparations|[Cc]onstruction|[Bb]âtiments communaux|[Oo]uvrages publics",
    "Voirie, urbanisme": r"[Vv]oirie|[Aa]lignements?|[Pp]avage|[Rr]ues?\b|[Nn]ettoiement|[Ee]clairage|[Ll]anternes",
    "Eau, fontaines, égouts": r"[Ff]ontaines?|\b[Ee]aux?\b|[ÉEé]gouts?|[Ll]atrines|[Aa]queduc|[Cc]hâteau d'[Ee]au",
    "Port, navigation, marine": r"\b[Pp]ort\b|[Nn]avigation|[Nn]avires?|[Bb]ateaux?|[Vv]oiliers?|[Mm]arine|[Mm]atelots|[Pp]ilotes?|[Qq]uais?\b|[Mm]ôle|[Jj]etée|[Ss]auveteurs|[Rr]ade|[Ff]erries?|[Pp]aquebot|[Tt]artanes|[Ll]amaneurs",
    "Pêche et conchyliculture": r"[Pp][êe]ch(?:e|eurs)|[Pp]oissons?|[Pp]oissonni|[Hh]uîtres|[Cc]onchylicult|[Mm]oules|[Pp]atrons[- ]pêcheurs|[Pp]rud'?homie",
    "Commerce et industrie": r"[Cc]ommerce|[Ii]ndustri|[Mm]anufacture|[Nn]égociants?|[Ff]abri(?:que|cation)|[Uu]sines?|[Dd]istill|[Tt]onneliers|[Ff]oudres",
    "Vins et viticulture": r"\b[Vv]ins?\b|[Vv]iticul|[Vv]endanges|[Vv]ignes?|[Tt]onneaux|[Bb]arriques|[Ff]oudres",
    "Agriculture": r"[Aa]gricult|[Rr]écoltes|[Bb]estiaux|[Ee]pizooties|[Ee]levage|[Cc]éréales|[Bb]lé\b|[Gg]rains",
    "Subsistances, ravitaillement": r"[Ss]ubsistances|[Rr]avitaillement|[Pp]ain\b|[Bb]oulangers?|[Bb]oucherie|[Vv]iande|[Rr]ationnement|[Pp]énurie",
    "Travail, emploi, syndicats": r"[Tt]ravail|[Cc]hômage|[Ee]mplois?|[Ss]yndica|[Gg]rèves?|[Oo]uvriers?",
    "Personnel communal": r"[Pp]ersonnel communal|[Ee]mployés de la [Mm]airie|[Tt]raitements?|[Aa]gents? communaux",
    "Police, ordre public": r"[Pp]olice|[Gg]endarmerie|[Gg]uet\b|[Oo]rdre public|[Dd]élits?|[Cc]ommissaires? de police",
    "Justice": r"[Jj]ustice|[Tt]ribunal|[Pp]rocès|[Pp]rocédures?|[Jj]ugements?|[Jj]urés",
    "Hygiène et santé": r"[Hh]ygiène|[Ss]anté|[Ee]pidémies?|[Cc]holéra|[Pp]este|[Vv]accin|[Mm]édecins?|[Hh][ôo]pital|[Aa]liénés|[Ll]azaret",
    "Assistance, bienfaisance": r"[Aa]ssistance|[Bb]ienfaisance|[Cc]harité|[Pp]auvres|[Mm]iséricorde|[Ss]ecours|[Oo]rphel|[Mm]endiants",
    "Cultes": r"[Cc]ultes?\b|[ÉEé]glises?|[Pp]aroisses?|[Cc]lergé|[Éé]vêques?|[Cc]uré|[Vv]icaires?|[Pp]rotestants?|[Cc]hapelles?|[Rr]eligieu|[Pp]resbytères?|[Mm]aisons? curiales?|[Dd]écanale",
    "Enseignement": r"[Ee]nseignement|[ÉEé]coles?|[Cc]ollège|[Ll]ycée|[Éé]tudiants?|[Hh]ydrographie|[Ii]nstituteurs?|[Rr]égent",
    "Culture, arts, spectacles": r"[Tt]h[ée][âa]tre|[Ss]pectacles?|[Cc]oncerts?|[Mm]usique|[Pp]eint(?:re|ure)|[Bb]eaux[- ]Arts|[Ee]xpositions?|[Cc]inéma|[Bb]ibliothèque|[Mm]usée|[Pp]oésie|[Pp]oèmes?|[Ll]ittérat",
    "Fêtes et cérémonies": r"[Ff]êtes?|[Cc]érémonies?|[Rr]éjouissances|[Ee]ntrées de (?:grands|divers)|[Vv]isites? (?:officielles?|de|à)|[Rr]éceptions?|[Tt]e Deum|[Ss]aint[- ]Louis \d{4}|[Ff]ête locale|[Ff]ête patronale",
    "Joutes nautiques": r"[Jj]o[ûu]tes?|[Jj]outeurs?|[Tt]ournois? de joutes",
    "Sports": r"[Ss]ports?|[Gg]ymnastique|[Tt]ir\b|[Tt]ennis|[Rr]ugby|[Ff]ootball|[Rr]égates?|[Cc]ourses?|[Nn]atation|[Aa]viron",
    "Tourisme, station balnéaire": r"[Tt]ouris|[Bb]alnéaire|[Pp]lages?|[Bb]aigneurs|[Cc]limatique",
    "Affaires militaires": r"[Mm]ilitaires?|[Aa]rmée|[Ss]oldats?|[Tt]roupes|[Rr]ecrutement|[Cc]onseil de révision|[Cc]lasses\b|[Cc]asernes?|[Gg]arnison|[Rr]égiment|[Bb]ataillon|[Ff]ortification|[Gg]ardes?[- ]côtes",
    "Guerre de 1914-1918": r"1914[- ]1918|[Gg]rande [Gg]uerre|[Pp]oilus|[Cc]hemin des Dames|[Tt]ranchées?|[Gg]uerre documentée|[Pp]ays de France|journaux de guerre",
    "Seconde Guerre mondiale": r"1939[- ]1945|[Oo]ccupation|[Rr]ésistance|[Dd]éportés?|S\.T\.O\.|[Ll]ibération|[Bb]ombardements?|[Pp]risonniers de guerre",
    "Anciens combattants, victimes de guerre": r"[Aa]nciens? combattants?|[Vv]ictimes de guerre|[Mm]onuments? aux morts|[Mm]orts (?:de la|pour)|[Mm]utilés|[Pp]upilles",
    "Révolution française": r"[Cc]onvention nationale|[Cc]omité de [Ss]alut public|[Bb]iens nationaux|[Ee]migrés|[Aa]n (?:II|III|IV|V|VI|VII|VIII)\b|[Rr]évolution|[Dd]istrict|[Ss]ans-culottes|[Aa]ssignats",
    "Distinctions honorifiques": r"[Rr]écompenses? honorifiques|[Bb]elles actions|[Mm]édailles?|[Ll]égion d'honneur|[Dd]iplômes",
    "Transports": r"[Tt]ransports?|[Tt]ramway|[Aa]utobus|[Cc]hemin de fer|[Ll]ocomotive|[Gg]are\b|[Mm]essagerie|[Aa]utomobiles?|[Vv]oitures",
    "Incendies, secours": r"[Ii]ncendies?|[Pp]ompiers|[Pp]ompes à incendie",
    "Intempéries, catastrophes": r"[Tt]emp[êe]tes?|[Cc]oups? de mer|[Ii]nond(?:é|ations?)|[Oo]rages?|[Mm]er démontée",
    "Cartes postales et iconographie": r"[Cc]artes? postales?|[Pp]hotograph|[Cc]lichés?|[Pp]laques? de verre|[Aa]quarell|[Gg]ravures?|[Dd]essins?",
    "Plans et cartographie": r"(?<!premier )(?<!arrière )(?<!arrière-)(?<!gros )\b[Pp]lans?\b|[Cc]artes? (?:de |du |des |topographique|géographique|IGN|marine|routière|d'état|cadastrale)|[Aa]tlas|[Cc]adastre napoléonien",
    "Presse": r"[Pp]resse|[Jj]ournaux|[Jj]ournal\b|[Rr]evues?\b|[Cc]oupures de presse|[Pp]ériodiques?",
    "Archives": r"[Aa]rchives",
}
MAT_RX = {k: re.compile(v) for k, v in MATIERES.items()}

for r in recs:
    c = r["cote"]
    t = text_of(r)
    # lieux
    for name, rx in LANDMARKS.items():
        if re.search(rx, t):
            add("lieux", name, c)
    for com in COMMUNES:
        if re.search(rf"\b{re.escape(com)}\b", t):
            add("lieux", com, c)
    for m in ODO.finditer(t):
        s = m.group(1)
        if s.split()[0] in STOP_ODO and len(s.split()) < 2:
            continue
        if re.match(r"^(?:[Pp]lace|[Pp]ont|[Cc]ours|[Jj]ardin|[Pp]lage) (?:de |d')?(?:la |du )?(?:Ville|Saint|Royal)$", s):
            pass
        if re.search(r"\b(?:Dr|Ch|St|Ste|Gal|Mal)$", s) or re.search(r"\s(?:Modification|Correspondance|Projet|Travaux|Aménagement|Acquisition|Vente)\b", s):
            continue
        add("lieux", norm_place(s), c)
    # institutions
    for m in INST_RX.finditer(t):
        s = m.group(0).strip()
        s = re.sub(r"^LA CETTOISE$|^La Cettoise$", "Société S.A.G. « La Cettoise »", s)
        s = re.sub(r"Soci[ée]t[ée] S\.A\.G\. [«\"]\s?LA CETTOISE\s?[»\"]", "Société S.A.G. « La Cettoise »", s)
        s = re.sub(r"^LA SÉTOISE$|^La Sétoise$", "« La Sétoise » (société de gymnastique)", s)
        s = re.sub(r"^[Aa]dm(?:inistration|\.) du district$", "Administration du district", s)
        s = re.sub(r"^[Aa]dm(?:inistration|\.) du départ(?:ement|\.)$", "Administration du département", s)
        s = re.sub(r"\s+(?:le|la|les|de|du|des|et|en|pour|d')$", "", s)
        if len(s.split()) == 1 and s.lower() in ("société", "association", "comité", "commission", "compagnie", "groupe", "office", "union", "caisse"):
            continue
        s = s[0].upper() + s[1:]
        add("institutions", s, c)
    # personnes
    found = set()
    for m in P3.finditer(t):
        if m.group(1) not in NOT_P3 and m.group(1) not in NOT_PRENOM:
            found.add(norm_person(m.group(1), m.group(2)))
    for m in P1.finditer(t):
        if m.group(1) not in NOT_PRENOM:
            found.add(norm_person(m.group(2), m.group(1)))
    for m in P2.finditer(t):
        nm = norm_person(m.group(1))
        if nm and not any(f and f.startswith(nm + " ") for f in found):
            found.add(nm)
    for m in P4.finditer(t):
        parts = m.group(1).rsplit(" ", 1)
        if parts[0] not in NOT_PRENOM:
            found.add(norm_person(parts[1], parts[0]))
    if r["source"] == "mod" and r["sous_serie"] in ("1A", "2A", "3A", "1B"):
        for m in P5.finditer(t):
            nm = m.group(1).split(" (")[0]
            if nm not in NOT_PRENOM and nm not in ("Lois", "Loi", "Adm", "Décret", "Arrêté", "Arrêtés"):
                found.add(norm_person(nm))
    for p in found:
        if p:
            add("personnes", p, c)
    # provenance (donateurs) -> personnes
    if r.get("provenance"):
        for m in re.finditer(rf"({PRENOM}(?: et {PRENOM})?)\s({NOM_MAJ})\b", r["provenance"]):
            for pr in m.group(1).split(" et "):
                add("personnes", norm_person(m.group(2), pr) or "", c)
        for part in re.split(r"\s+-\s+|;\s*", r["provenance"]):
            m = re.match(rf"^({PRENOM}(?: et {PRENOM})?)\s({NOM_MAJ})$", part.strip())
            if m:
                for pr in re.split(r" et ", m.group(1)):
                    add("personnes", norm_person(m.group(2), pr) or "", c)
            elif re.match(rf"^{NOM_MAJ}$", part.strip()):
                add("personnes", norm_person(part.strip()) or "", c)
    # matières
    for name, rx in MAT_RX.items():
        if rx.search(t) or rx.search(r.get("sous_serie_titre") or ""):
            add("matieres", name, c)

# lieux : « Quai de Bosc Canal » -> « Quai de Bosc » quand la forme courte est déjà un lieu fréquent
lk = IDX["lieux"]
for k in sorted(list(lk), key=len, reverse=True):
    words = k.split()
    for n in range(len(words) - 1, 1, -1):
        short = " ".join(words[:n])
        if short in lk and short != k and len(lk[short]) >= 3:
            lk[short] |= lk.pop(k); ORIG["lieux"].pop(k, None)
            break

# rattacher les personnes « NOM » seules à « NOM Prénom » quand il n'existe qu'un prénom pour ce nom
pk = IDX["personnes"]
full = defaultdict(list)
for k in pk:
    parts = ORIG["personnes"][k].split(" ", 1)
    if len(parts) == 2:
        full[key(parts[0])].append(k)
for k in list(pk):
    if " " not in ORIG["personnes"][k] and len(full.get(k, [])) == 1:
        pk[full[k][0]] |= pk.pop(k)
        ORIG["personnes"].pop(k)

# ------------------------------------------------------------------ chronologie
chrono = defaultdict(lambda: defaultdict(list))
for r in recs:
    d0, d1 = r.get("date_debut"), r.get("date_fin")
    if not (d0 or d1):
        continue
    d0 = d0 or d1; d1 = d1 or d0
    siecle = d0 // 100 + 1
    dec = d0 // 10 * 10
    chrono[siecle][dec].append({"cote": r["cote"], "dates": f"{d0}" if d0 == d1 else f"{d0}-{d1}", "intitule": r.get("intitule") or r.get("intitule_parent") or ""})

result = {k: sorted(({"nom": ORIG[k][e], "cotes": sorted(v)} for e, v in IDX[k].items()), key=lambda x: key(x["nom"]))
          for k in IDX}
result["chronologie"] = {str(s): {str(d): v for d, v in sorted(decs.items())} for s, decs in sorted(chrono.items())}
result["table_analytique"] = TA
(OUT / "index.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
print({k: len(result[k]) for k in ("personnes", "lieux", "matieres", "institutions")}, "TA", len(TA),
      "TA avec cotes", sum(1 for e in TA if e["cotes"]))
