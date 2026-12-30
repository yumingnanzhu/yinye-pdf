"""Conservative OCR-only spacing recovery from printed gaps. No language model."""
from __future__ import annotations
import bisect, functools, re
import numpy as np
from scan import fitz

# Restore an omitted separator only with a full US region / ZIP / telephone
# pattern. Do not rewrite account numbers, phone extensions or part identifiers.
_POSTAL=re.compile(r'\b(A[LKSZR]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|'
                   r'N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\s+'
                   r'(\d{5})([2-9]\d{2}([.-])\d{3}\4\d{4})(?!\d)')
_ZERO=re.compile(r'(?<![\w.])(\d{1,3})[oO](?=\s+(?:grams?|milligrams?|kilograms?|pounds?|ounces?|'
                 r'miles?|feet|yards?|inches|meters?|kilometers?|liters?|gallons?|degrees?|percent|'
                 r'million|billion|trillion)\b)',re.I)
_LONG=re.compile(r"[A-Za-z]{7,}")
_SHORT={'to','in','is','it','as','on','if','at','an','we','us','he','do','go','by','so','or','up','no','of','be','my'}
_LINK=re.compile(r'https?://|www\.|@|[a-z]/[a-z]|\w+\.(?:com|org|edu|net|gov)\b',re.I)
@functools.lru_cache(maxsize=4)
def widths(family):
    font=fitz.Font(family)
    return {chr(i):font.glyph_advance(i) for i in range(32,127)}

def infer(text,strip):
    """Test whether the ink clusters agree with all existing word boundaries
    and at least one missing boundary. Compare common serif and sans widths.
    Only insert spaces. Give up if the glyph positions are ambiguous.
    """
    h,w=strip.shape
    if h<11 or h>86 or w<3*h or len(text)>180 or not _LONG.search(text) or _LINK.search(text):return text
    if text.isupper() or not re.search('[a-z]{3}',text):return text
    tokens=text.split(' ')
    if not all(tokens):return text
    s=''.join(tokens);n=len(s)
    if not n or len(tokens)>n//2 or w/n>h*1.04:return text
    mandatory=set();eligible=set();start=0
    for word in tokens:
        for m in _LONG.finditer(word):
            if m[0].isupper():continue
            for j in range(m.start()+2,m.end()-1):
                if j-m.start()==2 and word[m.start():j].lower() not in _SHORT:continue
                if m.end()-j==2 and word[j:m.end()].lower() not in _SHORT:continue
                eligible.add(start+j)
        start+=len(word)
        if start<n:mandatory.add(start)
    if not eligible:return text
    margin=max(1,int(.07*h))
    dark=strip[margin:-margin]<173
    # Pale, heavily blurred text can leave gaps *within* a word as large as
    # the word spaces. Be conservative when there are few solid ink strokes.
    if not .04<dark.mean()<.52 or (strip<112).mean()<.027:return text
    ix=np.flatnonzero(dark.any(axis=0))
    if not len(ix):return text
    spaces=np.diff(ix)-1
    candidates=np.flatnonzero(spaces>=max(4,round(h*.18)))
    if not len(mandatory)<len(candidates)<=len(mandatory)+5:return text
    gaps=spaces[candidates]
    # Discount only completely white vertical bands, not the areas of dark ink.
    # Normalizing by the ink span lets justified and unjustified lines coexist.
    extent=int(ix[-1]-ix[0]+1-gaps.sum())
    if extent<=n*1.5:return text
    pos=(ix[candidates]+1-ix[0]-(np.cumsum(gaps)-gaps))/extent
    mean=extent/n
    fits=[]
    for family in ('tiro','tibo','helv','hebo'):
        adv=widths(family)
        marks=[0.]
        for c in s:marks.append(marks[-1]+adv.get(c,.53))
        ends=[];errors=[]
        for value in pos:
            x=value*marks[-1];j=bisect.bisect_left(marks,x)
            if j>0 and abs(x-marks[j-1])<abs(marks[j]-x):j-=1
            ends.append(j);errors.append(abs(marks[j]-x)*n/marks[-1])
        if len(set(ends))!=len(ends) or not mandatory<=set(ends):continue
        added=set(ends)-mandatory
        if not added<=eligible:continue
        if any(ends[k] in added and (errors[k]>.34 or gaps[k]<max(.17*h,.37*mean)) for k in range(len(ends))):continue
        if max(errors)>.56:continue
        # Do not split a short part out of the middle of a long word.
        if any(j-i<2 for i,j in zip(ends,ends[1:]) if i in added and j in added):continue
        fits.append((sum(e*e for e in errors)/len(ends),ends))
    if not fits:return text
    score,best=min(fits)
    capitals=all(s[i-1].islower()and s[i].isupper()for i in set(best)-mandatory)
    if score>(.105 if capitals else .065) or any(e!=best and cost<=score+.025 for cost,e in fits):return text
    return ' '.join(s[i:j] for i,j in zip([0]+best,best+[n]))

_MAIL_BOUNDARY=re.compile(r"(?i)\b((?:by\s+e-?mail|sen[dt]\s+e-?mail|send|write)\s+to)(?=[a-z][a-z._+-]{2,}@)")
_CAP_BOUNDARY=re.compile(r'(?<=[a-z]{3})(?=[A-Z][a-z0-9])|(?<=\d\.)(?=[A-Z][a-z])')

def printed_words(proposed,strip,mail=False):
    """Validate every proposed word against separate ink runs. A capital, an
    email prefix or an English dictionary alone cannot establish a space."""
    words=proposed.split()
    h,w=strip.shape
    if h<11 or h>86 or len(words)<3 or len(words)>28 or w<4*h:return False
    expected=[]
    for font in ('tiro','tibo','helv','hebo'):
        adv=widths(font)
        v=np.array([sum(adv.get(c,.53)for c in word)for word in words])
        expected.append(v/v.sum())
    edge=max(1,int(.08*h))
    accepted=None
    for level in (155,205):
        run=np.flatnonzero((strip[edge:-edge]<level).any(0))
        if len(run)<len(words)+2:return False
        gaps=np.diff(run)-1
        indices=np.argsort(-gaps,kind='stable')
        end=len(words)-1;cuts=np.sort(indices[:end])
        narrow=gaps[cuts].min()
        if narrow<max(3,round(h*.128)) or narrow<=gaps[indices[end]]:return False
        spans=[u[-1]-u[0]+1 for u in np.split(run,cuts+1)]
        if min(spans)<.18*h:return False
        if accepted is not None and np.max(np.abs(accepted-run[cuts]))>2:return False
        accepted=run[cuts]
        if not any(np.std(np.asarray(spans)/(v*sum(spans)))<(.055 if mail else .073)and
                   max(abs(np.array(spans)-v*sum(spans)))<(.20 if mail else .26)*h for v in expected):
            return False
    return True

def lead_extent(strip):
    """Count compact bold words before a lighter line of prose.

    Measure two binarizations independently. Reject a whole line of bold,
    the ordinary all-caps city prefix on a dispatch, or dirty paper.
    """
    h,w=strip.shape
    if not 12<=h<=60 or w<h*7:return
    readings=[]
    for threshold in (165,180):
        dark=strip[1:-1]<threshold
        if not .055<dark.mean()<.47:return
        cols=np.flatnonzero(dark.any(0))
        if not len(cols):return
        marks=np.flatnonzero(np.diff(cols)-1>=max(3,round(h*.135)))
        words=np.split(cols,marks+1);spans=[]
        for p in words[:7]:
            l=int(p[0]);r=int(p[-1])+1
            part=dark[:,l:r];lines=np.flatnonzero(part.any(1))
            height=int(lines[-1]-lines[0])+1
            if height<.39*h or r-l<.34*h:break
            spans.append((l,r,height,float(part.sum()/(height*(r-l)))))
        count=0
        for s in spans:
            if s[3]<.503:break
            count+=1
        if not 1<=count<=3 or len(spans)<count+2:return
        labels=spans[:count];body=spans[count:count+3]
        heights=[s[2]for s in labels];weights=[s[3]for s in labels]
        if max(heights)-min(heights)>2 or max(heights)>max(z[2]for z in body):return
        if min(weights)-np.mean([z[3]for z in body])<.101 or body[0][3]>=.49:return
        if labels[0][0]>.48*h or labels[-1][1]>.6*w:return
        readings.append((count,labels[-1][1],len(words)))
    (k,r,n),(m,s,o)=readings
    if k==m and abs(r-s)<=2:return k,r,n if n==o else None

def unglue_lead(text,strip):
    # A label like "NEXT STEPSThe ..." occupies a *different weight*
    # from the word that follows. Do not split a name such as McDonald.
    tokens=text.split()
    if not 3<=len(tokens)<=26 or not re.search(r'\b[A-Z]{3,}[a-z]',text):return text
    result=lead_extent(strip)
    if not result:return text
    k,r,count=result
    if count!=len(tokens)+1:return text
    split=re.fullmatch(r"([A-Z]{2,})([A-Z][a-z]{1,18}[,.;:]?)",tokens[k-1])
    if not split or any(not re.fullmatch(r'[A-Z]{1,10}(?:o[A-Z]{1,12})?',word)for word in tokens[:k-1]):return text
    label=' '.join(tokens[:k-1]+[split[1]])
    if len(label)<5:return text
    # The delimited word group must be consistent with the observed width.
    letters=label.upper().replace(' ','')
    if not .30*strip.shape[0]<=r/len(letters)<=.88*strip.shape[0]:return text
    return ' '.join([label,split[2],*tokens[k:]])

def restore(text,gray,box):
    x,y,X,Y=box
    if x>=X or y>=Y:return text
    text=_POSTAL.sub(r'\1 \2 | \3',text)
    text=_ZERO.sub(r'\g<1>0',text)
    if not _LINK.search(text):
        text=re.sub(r"\b([a-z]{3,})i(?=['’](?:m|ll|ve|d)\b)",r"\1 i",text)
    strip=gray[y:Y,x:X]
    if '@'in text:
        proposed=_MAIL_BOUNDARY.sub(r'\1 ',text)
        if proposed!=text and printed_words(proposed,strip,True):return proposed
        return text
    if not _LINK.search(text):
        proposed=unglue_lead(text,strip)
        if proposed!=text:return proposed
        proposed=re.sub(r'\b(since|until|before|after|during|from)((?:19|20)\d{2})\b',r'\1 \2',text,flags=re.I)
        if proposed!=text and printed_words(proposed,strip):return proposed
    value=infer(text,strip)
    if value==text and not _LINK.search(text):
        proposed=_CAP_BOUNDARY.sub(' ',text)
        if proposed!=text:
            proposed=infer(proposed,strip)
            if printed_words(proposed,strip):return proposed
    return value

def normalize(items,gray,native_count=0):
    """Leave the archival recognition and born-digital character data intact."""
    changed={};fixed=list(items)
    for index,(text,box,score) in enumerate(items):
        if index<native_count or score<.7:continue
        x,y,X,Y=box
        if not (0<=x<X<=gray.shape[1] and 0<=y<Y<=gray.shape[0]):continue
        value=restore(text,gray,box)
        if value!=text:
            changed[str(index)]=value
            fixed[index]=[value,box,score]
    # A faint printed dash is occasionally visible although the OCR dropped
    # it. Require a physical hyphen and an unambiguous lower-case suffix.
    for i in range(native_count,len(fixed)-1):
        text,box,score=fixed[i]
        if score<.93 or not re.search(r'[a-z]{3,}$',text):continue
        x,y,X,Y=box;h=Y-y
        if not 12<=h<=48 or not (0<x<X<=gray.shape[1] and 0<=y<Y<=gray.shape[0]):continue
        following=[j for j in range(i+1,min(len(items),i+40))if fixed[j][2]>=.93 and
            -.18*h<=fixed[j][1][1]-Y<=.47*h and abs(fixed[j][1][0]-x)<.65*h and
            re.match(r'^(?:ie|ing|ings|tion|tions|ment|ments|able|ible|ness|ated)\b',fixed[j][0])]
        if len(following)!=1:continue
        a=max(0,X-round(.48*h));z=min(gray.shape[1],X+round(h*.21))
        dark=gray[y:Y,a:z]<157
        top=int(h*.34);bottom=round(h*.76)
        occupied=np.flatnonzero(dark[top:bottom].any(0))
        if not len(occupied):continue
        seg=np.split(occupied,np.where(np.diff(occupied)>1)[0]+1)[-1]
        if not .19*h<=len(seg)<=.39*h or not X-2<=a+seg[-1]+1<=X+.16*h:continue
        blob=dark[top:bottom,seg[0]:seg[-1]+1]
        if dark[top-1:top,seg[0]:seg[-1]+1].any() or dark[bottom:bottom+1,seg[0]:seg[-1]+1].any():continue
        iy=top+np.flatnonzero(blob.any(1));thickness=iy[-1]-iy[0]+1
        if thickness>max(2,.15*h) or not .39*h<iy.mean()<.72*h:continue
        if blob.sum()<.73*len(seg)*thickness:continue
        changed[str(i)]=text+'-';fixed[i]=[text+'-',box,score]
    return fixed,changed

def fix_line_hyphens(frame,items):
    """Handle common inflections that are not hyphenated compounds.
    A dash is removed only if it actually ended a physical source line.
    """
    for b in frame['blocks']:
        if not re.search(r'\b(?:low|high|long|short)-',b['src'],re.I):continue
        for i,j in zip(b['ids'],b['ids'][1:]):
            stem=re.search(r'\b(low|high|long|short)-$',items[i][0].strip(),re.I)
            suffix=re.match(r'^(er|ered|ering|est)\b',items[j][0].strip())
            if stem and suffix:
                old=stem[1]+'-'+suffix[1]
                b['src']=b['src'].replace(old,stem[1]+suffix[1],1)
