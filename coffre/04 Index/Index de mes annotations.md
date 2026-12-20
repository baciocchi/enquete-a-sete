---
tags:
  - archives/index
---
# Index de mes annotations

Cette page recense automatiquement toutes les notes où quelque chose est écrit sous « Mes annotations ».
Elle demande le module communautaire **Dataview** avec l'option « Enable JavaScript queries » activée.

```dataviewjs
const H = '## Mes annotations';
const pages = dv.pages('"03 Fiches" or "04 Index"').where(p => p.file.name !== dv.current().file.name);
const rows = [];
for (const p of pages) {
  const txt = await dv.io.load(p.file.path);
  const i = txt.indexOf(H);
  if (i < 0) continue;
  const ann = txt.slice(i + H.length).trim();
  if (!ann) continue;
  rows.push([p.file.link, p.intitule || p.type || '', ann.split('\n').filter(l => l.trim())[0].slice(0, 200), p.file.mtime]);
}
rows.sort((a, b) => b[3] - a[3]);
dv.paragraph(`${rows.length} note(s) annotée(s)`);
dv.table(['Note', 'Intitulé', 'Début de l\'annotation', 'Modifiée'], rows);
```
