"""Look for inconsistent names within one page of a bilingual edition.

No lookup table, model or global substitutions. Only point to another block
with matching source words. Edition-wide statistics mix separate articles
and different people with the same surname.
"""
from __future__ import annotations
import collections
import re

WORD=r"[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{1,18}(?:[-'’]?[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{1,18})?"
CAPITAL=re.compile(r"(?<![\w'-])("+WORD+r")\b")
PAIR=re.compile(r"(?=(?<![\w'-])("+WORD+r")\s+("+WORD+r")\b)")
DOT=re.compile(r'(?<=[\u3400-\u9fff])[·•‧]([\u3400-\u9fff]{2,6})')
ZH_WORK=re.compile(r'《([^《》\n]{1,38})》')
EN_WORK=re.compile(r"""(?:^|[\s(,.:;])["'“‘]([A-Z][A-Za-z0-9’'.&!? \-:]{2,59}?)[,.!?]?["”’'](?=\W|$)""")
CONNECTORS={'An','The','His','Her','Our','My','Your','Its','Mr','Mrs','Ms','Miss',
            'Dr','By','In','From','To','At','For','On','Of','But','As','And','Why',
            'How','What','Who','That','Is','Was','It','He','She','After','Before',
            'This','Which','Major','General','Senator','Governor','Representative','Justice','Chief','Speaker',
            'Secretary','President','Vice','Director','Doctor','Professor','Head','Judge','Coach','When','With','Do','Did','Have','Had','Will','No','We'}

HONORIFIC=re.compile('先生|女士|太太|夫人|博士|教授|小姐|少校|议员|州长')
PRONOUN=re.compile(r'^(?:[“”‘’]|但是|然而|不过|但|如今|现在|随后|于是)*(?:两人|这位|这名|该剧|他们|她们|他|她)')

def likely_mention(name,src,text,full,rivals):
    """A pronoun or generic description can replace a repeated surname."""
    if name in text:return False
    if HONORIFIC.search(text):return True
    # Require multiple identical full names when the short form varies so
    # much that fewer than half of the paragraphs use the common spelling.
    if full>=3 and rivals:return True
    if PRONOUN.match(text):return False
    if re.match(r"^(?:[“'\"]|But |And |Then |Now )?"+re.escape(name)+r"\b",src):return True
    if full>=2 and '·' in text:return True
    if (re.search(r"\b(?:to|with|from|by) "+re.escape(name)+r"[.!?]?$",src)
            and not re.search(r'(?:他|她|两人|对方)[。？！]?$',text)):return True
    if re.search('他|她|两人|这位',text):return False
    return full>=2 or bool(re.search(re.escape(name)+r"['’]s\b",src))

def references(blocks):
    """Return tuples of (block, source spelling, observed translation, reference block, kind).

    Exclude split paragraphs: the source and translation break at different
    positions across columns and pages. A match in only one split is unreliable.
    """
    entries={};tokens=collections.defaultdict(set);leads=collections.defaultdict(set)
    pairings=collections.defaultdict(set);suffix=collections.defaultdict(set)
    books=collections.defaultdict(set);titles={}
    for b in blocks:
        if (b.get('linked_page') or b.get('retain') or b.get('chain') or b.get('addition') or b.get('manual') or
                b.get('auto_cell') or b.get('table_label') or
                b.get('role') not in ('title','sub','body','caption')):continue
        s=b.get('src','').strip()
        t=''.join(b.get('zh','').split())
        if not s or not t or len(s)>2000:continue
        i=b['id'];entries[i]=(s,t)
        for m in CAPITAL.finditer(s):
            name=m[1]
            if len(name)>=4 and name not in CONNECTORS:tokens[name].add(i)
        for m in PAIR.finditer(s):
            first,last=m.groups()
            if first not in CONNECTORS and last not in CONNECTORS and len(last)>=4 and not re.match(r'\s+'+WORD+r'\b',s[m.end(2):]):
                leads[last].add(first);pairings[last].add(i)
        for m in DOT.finditer(t):
            for k in range(2,len(m[1])+1):suffix[m[1][:k]].add(i)
        titles[i]={v.strip('“”「」')for v in ZH_WORK.findall(t)}
        for m in EN_WORK.finditer(s):
            title=m[1]
            if len(title.split())<=9 and not title.endswith(' '):books[title].add(i)
    result=[]
    # Only inspect candidates belonging to at least one explicit name
    # in the source, and to a middle-dot name in that same block in Chinese.
    # A dense roster should not turn the check into a quadratic page scan.
    by_block=collections.defaultdict(set)
    for zh,hits in suffix.items():
        for i in hits:by_block[i].add(zh)
    for name,ids in tokens.items():
        anchors=pairings.get(name)
        if not anchors or len(ids)<3 or len(leads[name])!=1:continue
        if len({entries[i][0] for i in ids})<3:continue
        matches=[]
        for zh in sorted(set().union(*(by_block[i] for i in anchors))):
            full=suffix[zh]
            hits={i for i in ids if zh in entries[i][1]}
            if len(hits)<3 or (len(hits)*2<len(ids) and len(anchors&full)<3):continue
            if hits!=ids and not (ids-hits-anchors) and len(anchors&full)<2:continue
            if not hits-anchors and len(anchors&full)<2:continue
            if not full<=ids:continue
            if len(anchors & full)<2 and not any(len(list(DOT.finditer(entries[i][1])))==1 for i in anchors&full):
                # Require evidence for this candidate independent of a co-occurring name.
                other=set.intersection(*(set(CAPITAL.findall(entries[i][0])) for i in hits))-{name}
                if any(word in tokens for word in other):continue
                if all(len(list(DOT.finditer(entries[i][1])))>=3 for i in anchors&full):continue
            matches.append((len(hits),len(anchors&full),len(zh),zh,hits,anchors&full))
        if not matches:continue
        top=max(matches)
        if any(m[:2]>=top[:2] and not top[3].startswith(m[3]) for m in matches):continue
        _,_,_,zh,hits,refs=top
        for i in sorted(ids-hits):
            if likely_mention(name,*entries[i],len(refs),2*len(hits)<len(ids)):
                result.append((i,name,zh,min(refs),'name'))
    # Compare quoted work titles only where a Chinese book-title bracket
    # actually occurs. Multiple works in a caption can have a different order.
    for en,ids in books.items():
        if len(ids)<3:continue
        counts=collections.Counter(q for i in ids if len(titles[i])==1 for q in titles[i])
        if not counts:continue
        zh,n=counts.most_common(1)[0]
        if n<2 or 2*n<=sum(counts.values()):continue
        refs=[i for i in ids if titles[i]=={zh}]
        if len({entries[i][0] for i in refs})<2:continue
        if not zh:continue
        for i in sorted(ids):
            if (titles[i] and zh not in titles[i] and
                    (len(titles[i])==len(set(EN_WORK.findall(entries[i][0]))) or
                     ''.join(en.split()) in titles[i]) and not any(q in entries[i][1] for q in ('“'+zh+'”','「'+zh+'」','该剧','该片'))):
                result.append((i,en,zh,min(refs),'work'))
    return result

def flag_variants(blocks):
    """Add advisory links only. A reviewed block can support a new reference,
    but a user's explicit decision never acquires a fresh warning.
    """
    by_id={b['id']:b for b in blocks}
    for i,original,form,related,kind in references(blocks):
        b=by_id[i]
        if b.get('reviewed'):continue
        item=dict(src=original,form=form,block=related,kind=kind)
        notes=b.setdefault('variants',[])
        if item in notes:continue
        notes.append(item)
        title='同页人名待核' if kind=='name' else '同页作品名待核'
        if title not in b.setdefault('flags',[]):b['flags'].append(title)
