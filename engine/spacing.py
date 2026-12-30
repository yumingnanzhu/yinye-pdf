"""Final optical spacing for the bundled CJK typefaces.

The source character stream stays intact. Positive PDF TJ values bring the
following glyph closer, negative ones open the gap. The unit is 1/1000 em.
No gap is added on the outside of a line. The painted line can get shorter
but can never extend beyond the rectangle used to fit the translation.
"""
from __future__ import annotations
import re

OPENS='（《〈【「『“‘'
CLOSES='）》〉】」』”’'
STOPS='，。！？；：、'
LATIN=re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[’'\-./][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*")
APOSTROPHE=re.compile(r"(?<=[A-Za-zÀ-ÖØ-öø-ÿ])’(?=[a-zA-ZÀ-ÖØ-öø-ÿ]| [A-Z])")
CJK=re.compile(r'[\u3400-\u9fff]')
def adjust(text,tracking):
    """Return sparse [index of preceding character, TJ displacement] pairs."""
    if len(text)<2:return []
    n=len(text)-1
    shifts=[0]*n
    step=max(0,round(tracking*1000))
    # U+2019 in these fonts is left aligned on a full em square. Its ink
    # occupies at most .26em, compared with a western apostrophe at .20em.
    for m in APOSTROPHE.finditer(text):shifts[m.start()]=620
    for i,(a,b)in enumerate(zip(text,text[1:])):
        if shifts[i]:continue
        if a in STOPS+CLOSES and b in OPENS:shifts[i]=455
        elif (a in STOPS+CLOSES and b in STOPS+CLOSES) or (a in OPENS and b in OPENS):
            shifts[i]=315
    if step>45 and CJK.search(text):
        # Treat words and multi-digit numbers like units. A run of CJK
        # justification must not make the letters of a URL look like initials.
        for m in LATIN.finditer(text):
            if len(m[0])<3:continue
            for i in range(m.start(),m.end()-1):
                if not shifts[i]:shifts[i]=step-25
    total=sum(shifts)
    if not total:return []
    # Redistribute a bounded amount only between ideographs or at a change
    # of script. Avoid stretching the white margins of another punctuation pair.
    gaps=[i for i,(a,b) in enumerate(zip(text,text[1:])) if not shifts[i]
          and (CJK.fullmatch(a) or CJK.fullmatch(b)) and a.isalnum() and b.isalnum()]
    if gaps:
        budget=min(total,len(gaps)*max(0,min(49,158-step)))
        for j,i in enumerate(gaps):
            shifts[i]=budget*j//len(gaps)-budget*(j+1)//len(gaps)
    return [[i,q]for i,q in enumerate(shifts) if q]

def tighten(text,over):
    """Fit a small overrun into side bearings at CJK punctuation, never inside a word."""
    import math
    need=math.ceil(1000*over)
    if not 0<need<=650 or APOSTROPHE.search(text):return []
    # At least .51 em of clear space on these sides in all bundled typefaces.
    # Keep at least .22 em, even in the strongest weight.
    edges=[i for i,(a,b)in enumerate(zip(text,text[1:]))
           if (a in STOPS+CLOSES and (CJK.fullmatch(b)or b.isdecimal()))
           or (b in OPENS and (CJK.fullmatch(a)or a.isdecimal()))]
    if need>285*len(edges):return []
    return [[i,k]for j,i in enumerate(edges)
            if (k:=need*(j+1)//len(edges)-need*j//len(edges))]

def apply(block,forced=None):
    """Apply after column fitting, inset wrapping and inline emphasis."""
    if (not block.get('runs') or block['role'] not in ('body','caption','small','sub','title')
            or any(block.get(k) for k in ('auto_cell','table_label','drop','retain','manual','tracking_applied'))):return
    for j,row in enumerate(block['runs']):
        text,x,y,size,face,tracking,length=row
        if face not in ('Song','Strong','Hei','Sans') or size<=0:continue
        if forced and j in forced:
            # Line fitting already accounted for the exact saved width.
            block.setdefault('tracking_applied',{})[str(j)]=forced[j]
            continue
        pairs=adjust(text,tracking/size)
        if not pairs:continue
        saved=sum(v for _,v in pairs)*size/1000
        if not 0<=saved<length:continue
        align=block.get('align','left')
        if not block.get('inline_label') and not block.get('wrap'):
            if align=='center':x+=saved*.5
            elif align=='right':x+=saved
        block.setdefault('tracking_applied',{})[str(j)]=pairs
        row[1]=round(x,3);row[6]=round(length-saved,3)

def command(glyphs,pairs):
    if not pairs:return '<'+''.join(glyphs)+'> Tj'
    words=[];start=0
    for i,move in pairs:
        if not start<=i<len(glyphs)-1:raise ValueError('文字间距记录与行长不符')
        words.extend(('<'+''.join(glyphs[start:i+1])+'>',str(int(move))))
        start=i+1
    words.append('<'+''.join(glyphs[start:])+'>')
    return '['+' '.join(words)+'] TJ'
