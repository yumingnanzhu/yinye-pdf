"""Resolve printed jumps only when a matching return marker and text support the pair.

The draft pages never change. A separate, atomic file holds the two halves of a
joint translation. Printed folios differ from PDF indexes in multi-section papers.
"""
from __future__ import annotations
import collections, re
from scan import ROOT,read,store
from layout import join_text

FORWARD=re.compile(r'^(?:continued on|turn to)\s+(?:page\s+)?([A-Z]?\d{1,4})[. ]*$',re.I)
RETURN=re.compile(r'^(?:continued\s+)?from\s+(?:page\s+([A-Z]?\d{1,4})|first\s+([A-Za-z]+)\s+page)\.?(?:\s+(.+))?$',re.I)
END=re.compile(r'[.?!:;…][”’")\]\x27]*$')
def folio(frame,items):
    w,h=frame['size']
    keys=set()
    for t,(l,y,r,Y),score in items:
        if score<.69 or y>h*.115 and Y<h*.945:continue
        if m:=re.fullmatch(r'([A-Z])(\d{1,4}|[Il])',t.strip()):
            if l<w*.23 or r>w*.77:keys.add(m[1]+('1' if m[2] in ('I','l') else m[2]))
        elif m:=re.search(r'\b\d{4}\s+([A-Z]\d{1,4})$',t.strip()):
            keys.add(m[1])
        elif re.fullmatch(r'\d{1,4}',t.strip()) and (y<h*.035 or Y>h*.965) and (l<w*.14 or r>w*.86):
            keys.add(t.strip())
    return next(iter(keys)) if len(keys)==1 else ''

def neighbor(frame,marker,forward):
    l,y,r,Y=marker['b'];em=frame.get('base',21)
    matches=[]
    for b in frame['blocks']:
        if b is marker or b.get('retain') or b['role']!='body' or not b['src'].strip():continue
        x,a,X,A=b['b']
        gap=(y-A if forward else a-Y)
        if -.4*em<=gap<2.35*em and min(r,X)-max(x,l)>.40*min(X-x,r-l):
            matches.append((gap,abs(l+r-x-X),b['id'],b))
    if not matches:return
    return min(matches)[-1]

def jumps(frame,no):
    for m in frame['blocks']:
        if m.get('retain'):continue
        tag=m['src'].strip()
        forward=FORWARD.fullmatch(tag)
        ret=RETURN.fullmatch(tag)
        if not forward and not ret:continue
        attached=not forward and ret[3]
        b=m if attached else neighbor(frame,m,bool(forward))
        if b is None or b.get('chain'):continue
        src=(ret[3] if attached else b['src']).strip()
        if forward:
            if len(src)<17 or END.search(src):continue
        elif not re.match(r'^[a-z]',src):continue
        yield dict(page=no,id=b['id'],tag=m['id'],src=src,original=b['src'],
                   to=forward[1].upper() if forward else '',
                   origin=ret[1].upper() if ret and ret[1] else '',
                   section=ret[2].lower() if ret and ret[2] else '',
                   prefix=(tag[:-len(src)].strip().rstrip('.') if attached else ''))

def possible(start,end,printed):
    a,b=start['page'],end['page']
    if b<=a or start['to']!=printed.get(b):return False
    if end['origin']:
        # An unnumbered front page may be cited as A1 or 1.
        if printed.get(a):return printed[a]==end['origin']
        return a==1 and end['origin'] in ('A1','1')
    # The masthead of a section cover may be embedded in an illustration.
    # Require the same printed section and a first-page folio.
    return (printed.get(a,'').endswith('1') and
            re.sub(r'\d+$','',printed[a])==re.sub(r'\d+$','',printed[b]) and
            re.sub(r'^\D+','',printed[a])=='1')

def resolve(markers,printed):
    outgoing=[x for x in markers if x['to']]
    incoming=[x for x in markers if not x['to']]
    pairs=[];taken=set()
    def key(a):return (a['page'],a['id'])
    def unique(high_confidence):
        # In a jump with multiple stories, a broken word plus an unmistakable
        # suffix can disambiguate one pair. Never pair by physical order alone.
        options=collections.defaultdict(list);counts=collections.Counter()
        for a in outgoing:
            if key(a) in taken:continue
            for b in incoming:
                if key(b) in taken or not possible(a,b,printed):continue
                if high_confidence:
                    if not a['src'].endswith('-') or not re.match(r'^(?:ing|ly|tion|tional|ment|ity|ers?|ed|ness|ism|ings|ations?|ernment|try|ese)\b',b['src']):continue
                options[key(a)].append(b)
                counts[key(b)]+=1
        for a in outgoing:
            candidates=options[key(a)]
            if len(candidates)!=1 or counts[key(candidates[0])]!=1:continue
            b=candidates[0]
            pairs.append((a,b));taken.update((key(a),key(b)))
    unique(True);unique(False)
    return pairs,[a for a in outgoing if key(a) not in taken]

def find(work,count):
    printed={};markers=[]
    for n in range(1,count+1):
        name=f'{n:03}.json';frame=read(work/'zh'/name)
        found=list(jumps(frame,n))
        if not found:continue
        file=work/frame.get('mode','small')/name
        items=read(file)['items'] if file.is_file() else []
        printed[n]=folio(frame,items)
        markers+=found
    return resolve(markers,printed)

def _phrase_boundary(text,choices,original,target,cost):
    """Move an otherwise arbitrary page split to a nearby natural pause.

    Never change an existing punctuation break. Bound both the expansion
    and the reduction on the shorter side of a pair of physical frames.
    """
    stops='，。！？；：、”’'
    if text[original-1] in stops:return original
    room=min(target,len(text)-target)
    if room<10:return original
    limit=min(11,max(2,room*.29))
    options=[i for i in choices if abs(i-target)<=limit and cost(i)<55 and
             text[i] not in '，。：；！、？）》】”’%％·的了者们' and
             text[i-1] not in '（“‘《【·第' and
             not (text[i-1].isascii() and text[i].isascii())]
    breaks=[i for i in options if text[i-1] in stops]
    if breaks:return min(breaks,key=lambda i:abs(i-target))
    # A long nominal phrase often has an attributive or a prepositional
    # phrase nearby. Split there before cutting a name, number, or compound.
    def connective(i):
        return (text[i-1]=='的' and text[i-2:i]not in ('目的','有的','似的','真的')
                or text[i:].startswith(('关于','对于','因为','虽然','为了','以及','其中','不过','但是','当时','作为','根据','包括','与此同时')))
    soft=[i for i in options if abs(i-target)<=5.6 and connective(i)]
    return min(soft,key=lambda i:abs(i-target)) if soft else original

def divide_pair(first,second,text,*,phrases=True):
    """Prefer a real phrase break, without stranding punctuation or Latin initials."""
    a=first['src'];b=second['src'];n=len(text)
    target=n*len(a)/(len(a)+len(b))
    def cost(j):
        d=abs(target-j)
        if text[j] in '，。；：、？！）》】”’%％·' or text[j-1] in '（“‘《【·':d+=100
        if text[j-1] in '，。：；？！、”':d-=min(10,max(3,target*.24))
        if text[j-1].isascii() and text[j].isascii():d+=80
        if text[j-1].isdigit() and text[j] in '亿万年月日千元岁倍':d+=100
        return d
    choices=range(max(1,int(target-max(3,min(13,target*.37)))),min(n,int(target+max(3,min(13,(n-target)*.42)))+1))
    if not choices:return
    j=min(choices,key=cost)
    if cost(j)>60:return
    if phrases:j=_phrase_boundary(text,choices,j,target,cost)
    x,y=text[:j].strip(),text[j:].strip()
    if not x or not y:return
    return x,y

def rebuild(work,count,generate,stopped=lambda:False,progress=lambda *args:None):
    import translate,refine
    pairs,unresolved=find(work,count)
    out={'revision':1,'pairs':[],'check':unresolved}
    for i,(a,b) in enumerate(pairs):
        if stopped():raise InterruptedError()
        progress(a['page'],i+1,len(pairs))
        # A joint suggestion must not replace part of an already edited story.
        def edited(m):
            name=f"{m['page']:03}.json"
            for file,key in [(ROOT/'proof'/work.name/name,m['original']),(work/'edits'/name,str(m['id']))]:
                if file.is_file() and (e:=read(file).get(key)):
                    if isinstance(e,str) or e.get('zh') or e.get('retain'):return True
            return False
        if edited(a) or edited(b):continue
        src=join_text([a['src'],b['src']])
        if len(src)>1300:out['check'].append(a);continue
        t=generate(src)
        if stopped():raise InterruptedError()
        result=divide_pair(a,b,t) if t else None
        flags=refine.issues(src,t or '','body')
        if not result or any(s in flags for s in ('无中文','空译文','译文偏短','额外说明','疑似重复','联系方式待核','年份待核')):
            out['check'].append(a);continue
        x,y=result
        if b['prefix']:
            heading=translate.literal(b['prefix'],'nav')
            if not heading:out['check'].append(a);continue
            y=heading+'\n'+y
        out['pairs'].append(dict(start=dict(a,zh=x),end=dict(b,zh=y),flags=flags))
    store(work/'continuations.json',out)
    return out

def apply(frame,work,page):
    file=work/'continuations.json'
    if not file.is_file():return
    data=read(file)
    if data.get('revision')!=1:return
    blocks={x['id']:x for x in frame['blocks']}
    def current(m):
        q=blocks.get(m['id'])
        return q if q and m['page']==page and q['src']==m['original'] and not q.get('retain') else None
    for m in data['check']:
        if q:=current(m):q['flags']=list(dict.fromkeys(q.get('flags',[])+['跨页接续待核']))
    for pair in data['pairs']:
        for key,other in [('start','end'),('end','start')]:
            m=pair[key];q=current(m)
            if not q:continue
            # After a partial re-scan, the other page may already be a new edition.
            neighbor=pair[other]
            remote=work/'zh'/f"{neighbor['page']:03}.json"
            linked=next((b for b in read(remote)['blocks'] if b['id']==neighbor['id']),None) if remote.is_file() else None
            if not linked or linked['src']!=neighbor['original'] or linked.get('retain'):
                q['flags']=list(dict.fromkeys(q.get('flags',[])+['跨页接续待核']))
                continue
            q['zh']=m['zh'];q['linked_page']=pair[other]['page']
            if m['prefix']:q['heading_lines']=1
            q['flags']=pair['flags']+[x for x in q.get('flags',[])if x=='识别待核']
