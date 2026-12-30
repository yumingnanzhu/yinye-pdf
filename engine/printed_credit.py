"""Verify a cropped image credit against an intact imprint on the same page.

This is only a pixel comparison. There is no word completion from a language
model. Decline on ambiguity, mixed type, uncertain edges or low correlation.
The caller must independently verify that the extension is a free text area.
"""
from functools import lru_cache
import re
from scan import fitz,np,cv2

_MARK=re.compile(r'^([^/]*[A-Z]\.?(?:/| FOR |, VIA | VIA ))([A-Z][A-Z .-]{1,44})$')

def attribution(s):
    m=_MARK.fullmatch(s.strip())
    if m and len(m[1])>=5 and len(re.sub('[^A-Z]','',m[1]))>=.65*len(m[1]):
        return m[1],m[2].strip()

def compact(s):
    return ''.join(s.upper().split())

@lru_cache(maxsize=2)
def _font():
    return fitz.Font('Times-Bold')

def ratio(phrase,line):
    return _font().text_length(phrase)/max(1,_font().text_length(line))

def letters(gray,r):
    x,y,X,Y=map(int,r)
    if min(x,y)<0 or X>gray.shape[1] or Y>gray.shape[0] or Y-y<7 or X-x<20:return
    ink=np.clip((231-gray[y:Y,x:X].astype('float32'))/190,0,1)
    if not ink.size or ink.mean()>.56:return
    a,b=np.where(ink>.48)
    if len(a)<45:return
    top,base,left,right=int(a.min()),int(a.max())+1,int(b.min()),int(b.max())+1
    if base-top<6 or right-left<(X-x)*.73:return
    return ink[top:base,left:right],x+right

def corr(a,b):
    if a.shape!=b.shape or min(a.shape)<2:return -1.
    return float(cv2.matchTemplate(a,b,cv2.TM_CCOEFF_NORMED)[0,0])

def word_images(gray,box,text):
    """Locate the widest spaces, declining lines with tied or uncertain gaps."""
    x,y,X,Y=box
    sample=letters(gray,[max(0,x-2),y,min(gray.shape[1],X+4),Y])
    if sample is None:return
    img,end=sample
    cols=np.flatnonzero((img>.34).any(0))
    gaps=np.diff(cols)-1
    count=len(text.split())-1
    if count<1 or len(gaps)<=count:return
    cuts=np.sort(np.argsort(-gaps)[:count])
    if gaps[cuts].min()<max(3,.28*img.shape[0]) or gaps[cuts].min()<=np.delete(gaps,cuts).max():return
    words=[]
    for z in np.split(cols,cuts+1):
        l=int(z[0]);r=int(z[-1])+1
        words.append((l+end-img.shape[1],r+end-img.shape[1],img[:,l:r]))
    return words

def split_imprint(items,b):
    """A gap between two OCR pieces can swallow one *interior* agency word."""
    if (len(b.get('ids',()))!=2 or len(b['lines'])!=1 or b.get('role')not in ('caption','credit','small','rubric')
            or any(b.get(k)for k in ('retain','reviewed','manual','linked_page','addition','overprint','transcript'))
            or len(b.get('chain',()))>1):return
    left,right=[items[i]for i in b['ids']]
    lead=attribution(left[0])
    if not lead or min(left[2],right[2])<.935 or not re.fullmatch('[A-Z]+(?: [A-Z]+)*',right[0]):return
    if compact(b['src'])!=compact(left[0]+right[0]):return
    x,y,X,Y=left[1];a,t,A,T=right[1]
    if (max(abs(t-y),abs(T-Y))>.28*(Y-y) or not 1.12*(Y-y)<a-X<5.6*(Y-y) or
            b['lines'][0]!=[x,min(t,y),A,max(T,Y)]):return
    from translate import CREDIT_AGENCIES
    names=[]
    prefix=lead[1].split();suffix=right[0].split()
    for agency,_ in CREDIT_AGENCIES:
        words=agency.split()
        if len(words)==len(prefix)+len(suffix)+1 and words[:len(prefix)]==prefix and words[-len(suffix):]==suffix:
            names.append(agency)
    if len(names)!=1:return
    return lead[0],names[0],len(prefix),[X,min(t,y),a,max(T,Y)]

def missing_word(gray,items,fr,b,parts):
    """Require pixel-level confirmation of the missing word AND both neighbors."""
    from layout import area,inter
    from translate import image_credit
    lead,name,j,gap=parts
    protected=fr.get('photos',[])+fr.get('preserve_boxes',[])
    if any(area(inter(b['lines'][0],p))for p in protected):return
    if any(i not in b['ids'] and area(inter(gap,a))for i,(_,a,_)in enumerate(items)):return
    fixed=lead+name
    full=word_images(gray,b['lines'][0],fixed)
    if not full:return
    n=len(name.split())
    line=full[-n:]
    l,r,_=line[j]
    if l<gap[0]-1 or r>gap[2]+1 or r-l<.7*(gap[2]-gap[0]):return
    if line[j-1][1]>gap[0]+1 or line[j+1][0]<gap[2]-1:return
    possible=[]
    for i,(raw,box,c)in enumerate(items):
        if c<.935 or i in b['ids'] or any(area(inter(box,p))for p in protected):continue
        cut=attribution(raw)
        if not cut or cut[1]!=name:continue
        ref=word_images(gray,box,raw)
        if not ref or area(inter(b['lines'][0],box)):continue
        checks=[]
        for (_,_,a),(_,_,z)in zip(line,ref[-n:]):
            h,w=a.shape
            if abs(h-z.shape[0])>1 or abs(w-z.shape[1])>max(1,.10*w):break
            x=cv2.GaussianBlur(a,(3,3),.54)
            y=cv2.GaussianBlur(cv2.resize(z,(w,h)),(3,3),.54)
            checks.append(corr(x,y))
        if len(checks)==n and min(checks)>=.90 and checks[j]>=.93:
            possible.append((min(checks),i))
    if not possible:return
    score,index=max(possible)
    return dict(block=b['id'],source=b['src'],transcript=fixed,zh=image_credit(fixed,'credit'),
                reference=index,similarity=round(score,4),area=b['b'],originalArea=b['b'],interior=gap)

def inside_line(img,fr,items):
    """Recovered credits stay traceable to their unmodified input and OCR IDs."""
    gray=None
    for b in fr['blocks']:
        parts=split_imprint(items,b)
        if not parts:continue
        if gray is None:gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
        resolved=missing_word(gray,items,fr,b,parts)
        if resolved:apply(b,resolved)
        elif '图片署名待核' not in b.setdefault('flags',[]):b['flags'].append('图片署名待核')

def similarity(incomplete,old,full,template,name,reference):
    """Right-align the line ends and test the unknown letters separately."""
    dest,right=incomplete
    src,_=template
    dh,dw=dest.shape;sh,sw=src.shape
    missing=right-old[2]
    target=round(dw*ratio(name,full))
    ref=round(sw*ratio(name,reference))
    if (not .64<=dh/sh<=1.55 or min(target,ref)<26 or not .63<=target/ref<=1.58 or
        missing<15 or missing>=target-6):return
    a=dest[:,-target:]
    a=cv2.GaussianBlur(a,(3,3),.55)
    best=None
    for adj in range(-min(9,ref//12),min(9,ref//12)+1):
        w=ref+adj
        if w<20 or w>sw:continue
        b=cv2.resize(src[:,-w:],(target,dh),interpolation=cv2.INTER_LINEAR)
        b=cv2.GaussianBlur(b,(3,3),.55)
        for shift in (-1,0,1):
            l=max(shift,0);r=min(target,target+shift)
            u=a[:,l:r];v=b[:,l-shift:r-shift]
            whole=corr(u,v)
            if best and whole<best[0]-.035:continue
            tail=corr(u[:,-missing:],v[:,-missing:])
            choice=(min(whole,tail),whole,tail)
            if not best or choice>best:best=choice
    return best

def candidates(gray,items,index,area):
    text,old,c=items[index]
    cut=attribution(text)
    if not cut or c<.88 or old[0]-area[0]>3:return
    lead,short=cut
    stem=compact(short)
    if len(stem)<3:return
    base=letters(gray,area)
    if base is None:return
    for j,(raw,box,qual)in enumerate(items):
        if j==index or qual<.935:continue
        parts=attribution(raw)
        if not parts:continue
        label=parts[1];key=compact(label)
        if len(key)-len(stem)<2:continue
        if not (key.startswith(stem)or len(stem)>=7 and key.startswith(stem[:-1])):continue
        proposed=lead+label
        # The amount of text that is supposedly missing must match the
        # physical width of the unaccounted-for ink.
        scale=ratio(label,proposed)
        tail=(1-ratio(short,label))*scale*(area[2]-area[0])
        if not .55*tail<=area[2]-old[2]<=1.62*tail:continue
        sample=letters(gray,box)
        if sample is None:continue
        scores=similarity(base,old,proposed,sample,label,raw)
        if scores:yield j,label,scores

def match(gray,items,frame,block,gap):
    """Only known photo agencies independently spelled out on this page.

    The possible completions come from the document. The agency vocabulary
    merely controls rendering. Never expand a name on spelling alone.
    """
    from layout import area,inter
    from translate import CREDIT_AGENCIES,image_credit
    if (len(block['ids'])!=1 or len(block['lines'])!=1 or gap['label']!='行尾文字'
            or block.get('manual') or block.get('retain') or block.get('overprint')
            or block.get('addition') or block.get('linked_page') or len(block.get('chain',()))>1
            or block['role'] not in ('caption','credit','small','rubric','body')):return
    idx=block['ids'][0];text=items[idx][0]
    if compact(block['src'])!=compact(text):return
    protected=frame.get('photos',[])+frame.get('preserve_boxes',[])
    if any(area(inter(gap['b'],p))for p in protected):return
    labels={compact(s):s for s,_ in CREDIT_AGENCIES}
    options=[]
    for j,label,(score,_,_)in candidates(gray,items,idx,gap['b']):
        if compact(label)not in labels or score<.73:continue
        if any(area(inter(items[j][1],p))for p in protected):continue
        options.append((score,j,labels[compact(label)]))
    if not options or len({s for _,_,s in options})!=1:return
    score,j,agency=max(options)
    if score<.82:return
    lead=attribution(text)[0]
    fixed=lead+agency
    zh=image_credit(fixed,'credit')
    if re.search(r'\b(?:FOUNDATION|COLLECTION|ARCHIVES?|MUSEUM|LIBRARY|AGENCY)\b',lead):
        zh=zh.replace('摄影　','图片来源　',1)
    return dict(block=block['id'],source=text,transcript=fixed,zh=zh,reference=j,
                similarity=round(score,4),area=gap['b'],originalArea=block['b'])

def apply(block,verified):
    """Retain OCR and edit identity. The reader looks at the transcript first."""
    block['verified_credit']=verified
    block['b']=verified['area']
    block['lines']=[verified['area']]
    if not block.get('transcript'):block['transcript']=verified['transcript']
    if not block.get('reviewed'):
        block.update(role='credit',align='right',zh=verified['zh'],indent=False,
                     flags=[v for v in block.get('flags',[]) if v not in ('无中文','残留外文','额外说明','译文偏短')])

def resolve(img,frame,items,gaps):
    if not gaps:return []
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    blocks={b['id']:b for b in frame['blocks']}
    left=[]
    for hint in gaps:
        b=blocks[hint['block']]
        verified=match(gray,items,frame,b,hint)
        if verified:apply(b,verified)
        else:left.append(hint)
    return left
