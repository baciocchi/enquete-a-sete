from html.parser import HTMLParser
class BBox(HTMLParser):
    """Lit la sortie de `pdftotext -bbox-layout` : pages -> blocs (≈ cellules) -> lignes -> mots."""
    def __init__(s):
        super().__init__(); s.pages=[]; s.blk=None; s.line=None; s.w=False
    def handle_starttag(s,t,a):
        a=dict(a)
        if t=='page': s.pages.append([])
        elif t=='block':
            s.blk={k:float(a[k.lower()]) for k in ('xMin','yMin','xMax','yMax')}; s.blk['lines']=[]; s.pages[-1].append(s.blk)
        elif t=='line':
            s.line={k:float(a[k.lower()]) for k in ('xMin','yMin','xMax','yMax')}; s.line['words']=[]; s.blk['lines'].append(s.line)
        elif t=='word': s.w=True
    def handle_endtag(s,t):
        if t=='word': s.w=False
    def handle_data(s,d):
        if s.w: s.line['words'].append(d)
def load(path):
    p=BBox(); p.feed(open(path,encoding='utf-8').read()); return p.pages
