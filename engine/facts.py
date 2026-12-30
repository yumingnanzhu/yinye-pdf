"""Conservative, local comparisons of quantities. A warning is a review cue, never proof."""
import re,functools
from colab_link.language import caution
from quantities import equivalents,unit_risks
from decimal import Decimal
# Match stable identifiers even when Chinese punctuation or a CJK word touches
# the address. Neither the translator nor the style pass may invent addresses.
CONTACT=re.compile(r"(?i)(?<![a-z0-9_@-])(?:(?:[a-z0-9_.+\-]+@|https?://)?(?:[a-z0-9\-]+\.)+(?:com|net|org|edu|gov|int|cn|us|uk|io|co|de|fr|it|ca|au|jp|news|info|me|ly|tv)(?![a-z])(?:/[a-z0-9_%+/?=&#:~.\-]*)?|(?:\+?1[ .-])?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4})(?![a-z0-9])")
def contacts(text):
    return [x[0].rstrip('.,:') for x in CONTACT.finditer(text)]
def restore_contacts(src,t):
    records=contacts(src)
    if not records:return t
    matches=list(CONTACT.finditer(t))
    if len(records)!=len(matches) or len(records)>1:return t
    old=records[0];dest=matches[0][0].rstrip('.,:')
    if old==dest:return t
    if re.search(r'\d{3}[ .-]\d{4}$',old) and not re.search(r'\d{3}[ .-]\d{4}$',dest):return t
    return t[:matches[0].start()]+old+t[matches[0].start()+len(dest):]
def stray_words(text):
    text=CONTACT.sub(' ',text)
    return re.findall(r'(?<![a-zA-Z@._/])(?!(?:news|team|with|from|into|down|plus|club|that|have|take|time|only|this|live|there|what|when|more)(?= [A-Z]))[a-z]{4,}(?![a-zA-Z@._/])',text)
MULT={'million':10**6,'billion':10**9,'trillion':10**12,'thousand':1000,'hundred':100,'百':100,'千':1000,'万':10000,'亿':10**8,'万亿':10**12,'千万':10**7,'百万':10**6,'十亿':10**9,'千亿':10**11,'百亿':10**10,'亿万':10**8}
def numbers(source,english):
    s=source.translate(str.maketrans('０１２３４５６７８９％','0123456789%'))
    s=equivalents(s,english)
    s=re.sub(r'(?<![\d.])\d{1,3}(?:,\d{3})+(?!\d)',lambda m:m[0].replace(',',''),s)
    s=re.sub(r'(?<!\d)\d{1,3}(?: \d{3})+(?!\d)',lambda m:m[0].replace(' ',''),s)
    s=re.sub(r'(?<!\d)\.(?=\d{3}(?!\d))','0.',s)
    if english:
        if re.search(r'\b(?:rates?|Fed|monetary|borrowing costs|ECB|central bank)\b',s,re.I):
            s=re.sub(r'(?i)\bquarter[- ]?point\b','0.25 pp',s)
            s=re.sub(r'(?i)\bhalf[- ]?point\b','0.5 pp',s)
        s=re.sub(r'(?i)(?<![\d.])(\d+(?:\.\d+)?)\s+basis[- ]points?\b',lambda m:str(Decimal(m[1])/100)+' pp',s)
        s=re.sub(r'\b(Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b',lambda m:{'oct':'10月','nov':'11月','dec':'12月'}[m[1][:3].lower()],s,flags=re.I)
        s=re.sub(r'(?i)\b(?:sixers|76ers)\b','76',s)
        s=re.sub(r'(?i)\bten\b','10',s)
        s=re.sub(r'(?i)\b((?:18|19|20)00)s\b',r'\1年代',s)
    else:
        s=s.replace('半个百分点','0.5个百分点').replace('四分之一个百分点','0.25个百分点')
        s=re.sub(r'(?<![\d.])(\d+(?:\.\d+)?)\s*个?基点',lambda m:str(Decimal(m[1])/100)+'个百分点',s)
        s=s.replace('百万分之',' ppm ')
        s=re.sub('([二三四五六七八九])十(?:多岁|来岁|几岁)',lambda m:str(10*('一二三四五六七八九'.index(m[1])+1))+'岁',s)
        s=re.sub(r'(?:21世纪初|(?:本世纪|21世纪|新世纪)(?:头十年|第一个十年))','2000年代',s)
    out=set()
    for m in re.finditer(r'(?<!\d)(\d+(?:\.\d+)?)(?:\s*(thousand|million|billion|trillion|hundred|percent|per cent|%|[百千万十]亿|[百千]万|万|亿|千|百))?',s,re.I):
        n=Decimal(m[1]);unit=(m[2]or'').lower()
        if unit in MULT:n*=MULT[unit]
        currency=(m.start()>0 and s[m.start()-1]in '$£€￥') or re.match(r'\s*(?:dollars?\b|euros?\b|pounds?\b|(?:美|欧|英|加|澳|港|日|人民)?[元镑币])',s[m.end():],re.I)
        if n>=10 or '.' in m[1] or unit in ('percent','per cent','%') or currency:out.add(n)
    return out
def discrepancies(src,zh):
    if not re.search('[0-9]',src+zh) and not re.search(r'(thousands|millions|billions|trillions)',src,re.I):return set(),set()
    src_nums=numbers(src,True);dst_nums=numbers(zh,False)
    missing,extra=src_nums-dst_nums,dst_nums-src_nums
    return missing,extra

# Use narrow, unambiguous patterns. "a major change", a title in a play or a
# sports score must never be treated as a rank, a legal citation or a rate.
RANKS=(
    (r'(?:Maj\.|Major) Gen(?:eral|\.)','少将'),
    (r'(?:Lt\.|Lieutenant) Gen(?:eral|\.)','中将'),
    (r'(?:Lt\.|Lieutenant) Col(?:onel|\.)','中校'),
    (r'(?:Maj\.|Major)','少校'),
    (r'(?:Col\.|Colonel)','上校'),
    (r'Master (?:Sgt\.|Sergeant)','军士长'),
)
@functools.lru_cache(1024)
def role_terms(src):
    pairs=[]
    remaining=src
    for pattern,render in RANKS:
        token=r'\b'+pattern+r'(?= +[A-Z][a-z])'
        matches=re.findall(token,remaining)
        if matches:
            for word in dict.fromkeys(matches):
                if '.' not in word and not re.search(r'\b(?:troops|military|army|air force|marines|soldier|pilot|service members|veterans|war|sergeant|general|colonel|base|navy|brigade|commander)\b',src,re.I):continue
                if word in ('Maj.','Major') and re.search(r'\bMaj(?:or|\.) (?:League|Lazer|Events|Changes|Issues|Problems|Cities|Companies|News|Players)\b',src):continue
                pairs.append((word,render))
            remaining=re.sub(token,' ',remaining)
    if re.search(r'\b(?:rate[s]?|Fed|monetary|borrowing costs|ECB|central bank)\b',src,re.I):
        for word,render in ((r'quarter[- ]?point','0.25个百分点'),(r'half[- ]?point','0.5个百分点')):
            for match in re.findall(r'\b'+word+r'\b',src,re.I):pairs.append((match,render))
    return tuple(dict.fromkeys(pairs))

def term_warnings(src,zh):
    flags=[]
    for _,render in role_terms(src):
        if '百分点' in render:
            patterns=('0.25个百分点','25个基点','25基点','四分之一个百分点') if render.startswith('0.25') else ('0.5个百分点','50个基点','50基点','半个百分点')
            if not any(e in zh.replace(' ','') for e in patterns):flags.append('利率单位待核')
        elif render not in zh:flags.append('军衔待核')
    if re.search(r'\bTitle [IVX]+\b',src) and re.search(r'(?i)\b(?:sue[ds]?|law|litigation|violation|E\.E\.O\.C\.|rights|discrimination|provisions?)\b',src):
        if '平等就业机会法' in zh and 'Equal Employment Opportunity Act' not in src:flags.append('法规名称待核')
        if re.search('《[^》]{1,23}法案?》',zh) and not re.search(r'(?i)\b(?:Act|Code|Statute|civil rights|law)\b',src):flags.append('法规名称待核')
        if '第' not in zh and 'Title' not in zh:flags.append('法规编号待核')
    if re.search(r'\b(?:percentage[- ]points?|basis[- ]points?)\b',src,re.I) and not re.search('百分点|基点|个点',zh):flags.append('利率单位待核')
    if re.search(r'\bat least (?:\d+|one|two|three|four|five)\b',src,re.I) and not re.search(r'至少|不低于|不少于|起码|以上|最少|还要|不下',zh):flags.append('下限待核')
    if re.search(r"(?i)\bborn (?:into slavery|enslaved|a slave)\b",src) and not re.search(r'生(?:来|下|时|而|就|即|为|是|的).{0,9}(?:为奴|奴隶(?!制|时代|社会))|奴隶出身|生而为奴|生即为奴|生为奴|出生.{0,7}就.{0,4}奴隶(?!制)',zh):
        flags.append('身份待核')
    if re.search(r"(?i)\b(?:off|quit|gave up|kicked) (?:hard )?(?:drugs|alcohol|heroin|cigarettes|smoking|drinking|opioids?)\b",src) and re.search(r'戒不掉|戒不了|没法戒|无法戒|(?:彻底|严重|仍然|已经|完全)上瘾|越来越依赖',zh):
        flags.append('语义可能相反')
    if re.search(r"(?i)\b(?:loss|lost)\b",src) and re.search(r'丧亲|失去亲人|亲人离世|亲人去世',zh) and not re.search(r"(?i)\b(?:life|famil(?:y|ies)|death|loved ones?|bereavement|passed away|died|dead|killed|relatives?|children|son|mother|father|daughter|brother|sister|funeral)\b",src):flags.append('损失对象待核')
    if re.search(r"\b(?:Mr|Ms|Mrs)\. [A-Z]",src) and re.search(r"\bMr\. ([A-Z][a-z]+)\b",src):
        men=set(re.findall(r'\bMr\. ([A-Z][a-z]+)\b',src))
        women=set(re.findall(r'\bM(?:rs|s)\. ([A-Z][a-z]+)\b',src))
        if men & women and (not re.search('女士|小姐|夫人|她',zh) or not re.search('先生|(?<!其)他(?!人|物|国|处|方)',zh)):flags.append('同姓人物待核')
    if re.search(r'(?i)\b(?:tackles?|tore (?:his|her) Achilles|passing game|touchdown|rebounds?|hits? per game|scored .{1,6}goals?)\b',src) and '执教' in zh and not re.search(r'(?i)\b(?:coach|manager|coached|coaching|managing|managed)\b',src):flags.append('球员身份待核')
    if re.search(r'(?i)\b(?:parents?|guardians?)\b.{1,170}\b(?:care for|look after)\b.{0,38}\b(?:children|child|kids?) if they (?:are|get) detained\b',src) and re.search(r'(?:孩子|子女|儿童|小孩).{0,4}被(?:扣留|拘押|关押|拘留)',zh):flags.append('拘留对象待核')
    if re.search(r'(?i)\b(?:warned|denied|reported|alleged|accused)\b',src) and re.search(r'已被证实|已获证实|确认属实|坐实了',zh) and not re.search(r'(?i)\b(?:confirm(?:ed)?|prove[dn]?|verified|supported by evidence)\b',src):flags.append('确定程度待核')
    return list(dict.fromkeys(flags))

_LOCATOR=re.compile(
    r'(?i)(?:^|[.,:;]\s+)(?:(?:from|at|in)\s+(?:the\s+)?)?'
    r'(?P<first>left|right|above|below|center|centre|top|bottom|upper|lower|clockwise)'
    r'(?:(?P<and>\s+and)?\s+(?P<second>left|right|above|below|center|centre|top|bottom))?'
    r'(?=\s*[,.:;]|$)')
_LOCATION_CUES={
    'left':'左','right':'右','above':'上图|图上|上方|上面|上排|上部|上边|上照|左上|右上|上左|上右|上、|上与|上和|上及|（上）',
    'below':'下图|图下|下方|下面|下排|下部|下边|下照|左下|右下|下左|下右|下、|下与|下和|下及|（下）',
    'center':'中间|中央|正中|中图|图中|居中|（中）','clockwise':'顺时针|时针方向'}
_AXIS={'center':'center','centre':'center','upper':'above','top':'above','lower':'below','bottom':'below'}

def caption_risks(src,zh):
    """Photograph locators, not arbitrary uses of 'left' or 'right' in prose.
    Distinguish two photos ('above and left') from one corner ('upper left').
    Warnings are advisory. The function never adds a location to a translation.
    """
    result=[];compact=re.sub(r'\s+','',zh).replace('(','（').replace(')','）')
    for m in _LOCATOR.finditer(src):
        labels=[q.lower() for q in (m['first'],m['second']) if q]
        required=[_AXIS.get(q,q)for q in labels]
        if any(not re.search(_LOCATION_CUES[d],compact)for d in required):
            result.append('图注方位待核');break
        if m['and'] and len(required)==2:
            letters={'above':'上','below':'下','left':'左','right':'右'}
            a,b=[letters.get(d)for d in required]
            if a and b and (a+b in compact or b+a in compact) and compact.count(a)==compact.count(b)==1:
                result.append('多图位置待核');break
    return result

def risk(src,zh):
    out=list(dict.fromkeys(term_warnings(src,zh)+caution(src,zh)+unit_risks(src,zh)))
    if re.search(r'(?i)\b(?:the|a|its|their|his|her) first\b[^.?!]{2,85}\bin (?:nearly |almost |over |more than )?(?:\d+|[a-z-]+) (?:days|weeks|months|years|decades)\b',src) and re.search(r'(?:历时|为期|时长|持续了|长达).{0,7}(?:天|周|月|年)',zh):
        out.append('时间跨度待核')
    if re.search(r'(?i)\b(?:Mr\.|him\b|he\b|his\b)',src) and not re.search(r'(?i)\b(?:her|she|Ms|woman|mother|wife|daughter|sister|girl)\b',src) and '她' in zh:out.append('指代待核')
    if re.search(r'(?i)\b(?:Ms\.|her\b|she\b)',src) and not re.search(r'(?i)\b(?:his|he|him|Mr|man|father|husband|brother|son|boy)\b',src) and re.search('(?<!其)他(?!人|方|者|们|乡|日|处|国)',zh):out.append('指代待核')
    if sorted(contacts(src))!=sorted(contacts(zh)):out.append('联系方式待核')
    if re.search(r'(?i)\beither\b.+\bor (?:else )?without\b',src) and not re.search(r'不论|无论|也会|照样|都会|仍然|没.{0,10}也|即便',zh):out.append('限定语待核')
    # Do not try to interpret telephone numbers, web paths, edition numbers or stock symbols.
    cleaned=re.sub(r'https?://\S+|www\.\S+|[A-Za-z]+\d+[A-Z0-9]{6,}','',src)
    if len(cleaned)<16 or len(cleaned)<.65*len(src):return out
    missing,extra=discrepancies(src,zh)
    if missing or extra:out.append('数字待核')
    if re.search(r'\btens of thousands\b',src,re.I) and ('数十万' in zh or '几十万' in zh) and not re.search(r'hundreds of thousands',src,re.I):out.append('数量级待核')
    until=bool(re.search(r'(?i)\b(?:not|never|\w+n[’\x27]t)\b.{0,75}\buntil\b',src) and re.search('才|方能|方可',zh))
    if not until and re.search(r'(?i)\b(?:did|does|will|would|can|could|was|were|do|has|had|have|is|are)(?: not|n[’\x27]t)\b|\b(?:never|cannot)\b',src) and not re.search('未|没|无|不|并非|绝非|否|别|禁止|难以|拒绝|免|失去|避免|无法|尚待|而非|从来|莫|毋|毫|难|休想|除非|鲜有|哪有',zh):out.append('否定待核')
    if len(src)>75 and re.search(r'[“”"]',src) and not re.search(r'[“”"‘’「」『』《》]',zh):out.append('引语待核')
    return out
