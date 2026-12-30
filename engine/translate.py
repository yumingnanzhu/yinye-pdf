"""Offline newspaper translation, persistent segment cache and checks."""
from __future__ import annotations
import hashlib, sqlite3, time, re
from concurrent.futures import ThreadPoolExecutor, as_completed
from scan import ROOT,CACHE,read,store
from layout import join_text,width,file_rules
from facts import restore_contacts,stray_words,contacts,role_terms,term_warnings
from quantities import missing_years
from localmt import Model, VERSION
from editorial import conversation_ids,dialogue_context,literal_reply
SECTIONS={'International':'国际','National':'美国国内','News':'新闻','Opinion':'观点','Arts':'艺术','Business':'商业','Sports':'体育','Obituaries':'讣闻','Thursday Styles':'周四风尚','ThursdayStyles':'周四风尚','Styles':'风尚','Weather':'天气','The Weather':'天气预报','Inside The Times':'时报导览','News Analysis':'新闻分析','Crossword':'填字游戏','Weather Report':'天气预报','Corrections':'更正','The Digest':'财经简讯','Pro Football':'职业橄榄球','College Basketball':'大学篮球','Pro Basketball':'职业篮球','Hockey':'冰球','Letters':'读者来信','Comment':'评论','Analysis':'分析','Soccer':'足球','The 47th President':'美国第47任总统','War in the Middle East':'中东战事','People Places Things':'人物 · 地点 · 物件','Artificial Intelligence':'人工智能','The Story Behind the Story':'报道背后','Today’s Paper':'今日报纸',"Today's Paper":'今日报纸','Quote of the Day':'今日引语','A Notable Number':'数字看点','The Newspaper and Beyond':'报纸内外','A Headline From History':'历史上的今天','Facts of Interest':'趣闻拾零','On the Scene':'现场直击','The Mini Crossword':'迷你填字游戏','Here to Help':'生活指南','Video':'视频','Interactive':'互动','Quiz':'小测验','Across':'横向','Down':'纵向','Answer to Previous Puzzle':'上期答案','The New York Times':'《纽约时报》'}
SECTIONS={k.upper():v for k,v in SECTIONS.items()}
COMMON={"el niño":"厄尔尼诺","el nino":"厄尔尼诺","nvidia":"英伟达","the new york times":"《纽约时报》","novaya gazeta":"《新报》","jensen huang":"黄仁勋","anthropic":"Anthropic","the fed":"美联储","xi jinping":"习近平","ice agents":"美国移民与海关执法局探员","jd vance":"J.D.万斯","cornell university":"康奈尔大学","fraternity member":"兄弟会成员","fraternity president":"兄弟会会长","white carnations":"白色康乃馨","donald trump":"唐纳德·特朗普","president trump":"特朗普总统","mr. trump":"特朗普"}
TERMS=COMMON.copy()
def use_glossary(work):
    """Each translation worker is scoped to one book. Never inject this issue's surnames into another book."""
    path=ROOT/'proof'/(work.name+'.terms.json')
    custom=read(path) if path.is_file() else {}
    TERMS.clear()
    TERMS.update(COMMON)
    TERMS.update({a.strip().lower():b.strip() for a,b in custom.items() if a.strip() and b.strip()})
MONTHS={m:i for i,m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split(),1)}
MARKET_HEADS={
    'best performers':'涨幅榜','worst performers':'跌幅榜','most active':'成交最活跃',
    'volume':'成交量','volume in mil.':'成交量（百万）','close change':'收盘价　涨跌幅',
    'close change in mil.':'收盘价　涨跌幅　百万股',
    'market holiday':'休市','s&p 500 companies':'标普500成分股','s&p 500 index':'标普500指数',
    'the s&p 500 index':'标普500指数','nasdaq composite index':'纳斯达克综合指数',
    'dow jones industrials':'道琼斯工业平均指数','10-year treasury yield':'10年期美国国债收益率',
    'municipal bonds':'市政债券','total return':'总回报率','total assets in bil.':'总资产（十亿）',
    'sector performance':'板块表现','s&p 500 sectors':'标普500各板块',
    'consumer rates':'个人存贷款利率','commodities':'大宗商品','currencies':'外汇','bonds':'债券',
    'stocks & bonds':'股市与债市','powered by':'数据提供','gold (n.y.)':'黄金（纽约）',
}
def markets_page(blocks):
    # Ambiguous words such as Volume and Close are financial labels only on
    # pages with several distinct, short market indicators.
    labels={' '.join(b['src'].lower().split()) for b in blocks if len(b['src'])<=60}
    anchors=[r'\bs\s*&\s*p\s*500\b',r'\bnasdaq\s*composite\b',r'\bdow\s*jones\b',
             r'\btreasury yield\b',r'\bstocks? (?:&|and) bonds?\b',r'\bmunicipal bonds\b',
             r'^close change$',r'^total return$']
    return sum(any(re.search(a,s) for s in labels) for a in anchors)>=2

def market_label(s):
    t=' '.join(s.split()).lower()
    if t in MARKET_HEADS:return MARKET_HEADS[t]
    m=re.fullmatch(r'(\d+)[ -]months? performance\s*:\s*([+−-]?\s*\d+(?:\.\d+)?\s*%)',t)
    if m:return f'近{m[1]}个月涨跌幅　{m[2]}'
    m=re.fullmatch(r'(\d+)\s*(?:yrs?|years?)\.?',t)
    if m:return m[1]+'年'
    m=re.fullmatch(r'(s\s*&\s*p\s*500|nasdaq\s*composite\s*index|dow\s*jones\s*industrials)\s*([\d.,]+)\s*([↑↓]?)\s*([−+-]?\d+(?:\.\d+)?%)',t)
    if m:
        label={'s':'标普500','n':'纳斯达克综合指数','d':'道琼斯工业平均指数'}[m[1][0]]
        return f'{label}　{m[2]}　{m[3]}{m[4]}'

CREDIT_AGENCIES=(('THE NEW YORK TIMES','纽约时报'),('THE CANADIAN PRESS','加拿大通讯社'),('ASSOCIATED PRESS','美联社'),
                 ('REUTERS','路透社'),('GETTY IMAGES','盖蒂图片社'),('SHUTTERSTOCK','Shutterstock'),('AGENCE FRANCE-PRESSE','法新社'))

def image_credit(text,role):
    """Translate the function of a photo credit, leaving unfamiliar names intact."""
    # Do not treat a normal sentence or a place on a travel route as an attribution.
    short_via=bool(role in ('small','caption','rubric') and len(text)<82 and
        re.fullmatch(r"VIA [A-ZÀ-Ž][A-ZÀ-Ž.'’ \-]{1,75}",text))
    if role!='credit' and not short_via:return None
    t=re.sub(r'^(?:PHOTOGRAPH(?:S|Y)?|PHOTO(?:S)?) BY +','',text)
    for agency,zh in CREDIT_AGENCIES:
        t=re.sub(r'(?<![A-Z])'+re.escape(agency)+r'(?![A-Z])',zh,t)
    if t.startswith('VIA ') and t[4:].strip():return '图片由'+t[4:].strip()+'提供'
    t=re.sub(r'\s*(?:/| FOR )\s*','／',t)
    m=re.fullmatch(r'(.+?)[,.]? +VIA +([^,;]+)',t)
    if m:t=m[1]+'，经'+m[2]+'提供'
    return '摄影　'+t

def literal(s,role=''):
    t=s.strip()
    if role=='weather':
        from weather_tables import fixed
        if value:=fixed(t):return value
    if role=='market' and (label:=market_label(t)):return label
    if t.upper()=='FACTSET':return 'FactSet'
    if role in ('running','rubric','sub','nav'):
        if m:=re.fullmatch(r'(\d{1,2})\s+(ENERGY|SPORTS|MEDIA|BUSINESS|TECH|ARTS|OPINION|FINANCE|TELEVISION|FILM|THEATER)',t):
            return m[1]+'　'+dict(ENERGY='能源',SPORTS='体育',MEDIA='媒体',BUSINESS='商业',
                                 TECH='科技',ARTS='艺术',OPINION='观点',FINANCE='金融',TELEVISION='电视',FILM='电影',THEATER='戏剧')[m[2]]
    if role=='dialogue' and (reply:=literal_reply(t)):return reply
    if role=='running':
        # A masthead may put the (undated) weekday between two slashes.
        # Do not move the year in front of the day or invent a month/day.
        label=re.fullmatch(r'([^/|]+?)\s*[/|]\s*(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)\s*[/|]\s*(\d{4})',t.upper())
        if label:
            weekday='一二三四五六日'['MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY'.split().index(label[2])]
            return SECTIONS.get(label[1],TERMS.get(label[1].lower(),label[1]))+' / 星期'+weekday+' / '+label[3]+'年'
        t=re.sub(r'(?<=[A-Z])(?=\d{1,2},)', ' ',t.replace('YORKTIMES','YORK TIMES').replace('TIMES','TIMES ').replace('NEWYORK','NEW YORK'))
        t=re.sub(r',(?=\d{4})',', ',t)
        t=' '.join(t.split())
    if t in ('The Athletic','Snapchat','Instagram','TikTok','YouTube','WhatsApp','OpenAI','SpaceX','Anthropic','Facebook','Signal','FactSet'):return t
    if t.lower()=='from first business page':return '上接商业版头版'
    if t.lower()=='from first sports page':return '上接体育版头版'
    if t.upper() in SECTIONS:return SECTIONS[t.upper()]
    if t.lower() in TERMS:return TERMS[t.lower()]
    m=re.fullmatch(r'([A-Za-z]{3})[a-z]*\.? (\d\d?), (\d{4})',t)
    if m and m[1].lower() in MONTHS:return f'{m[3]}年{MONTHS[m[1].lower()]}月{int(m[2])}日'
    m=re.fullmatch(r'(?:(iOS Messages|Snapchat|WhatsApp|iMessage|Telegram) )?(Mon|Tue|Wed|Thu|Fri|Sat|Sun),? ([A-Za-z]{3})\.? (\d\d?) at (\d\d?):(\d\d) ([AP])\.?\s?M\.?',t,re.I)
    if m and m[3].lower() in MONTHS and 1<=int(m[5])<=12 and int(m[6])<60:
        label='iOS 信息' if (m[1] or '').lower()=='ios messages' else m[1]
        weekday='一二三四五六日'['mon tue wed thu fri sat sun'.split().index(m[2].lower())]
        hour=int(m[5])%12+(12 if m[7].upper()=='P' else 0)
        return (label+'\n' if label else '')+f'{MONTHS[m[3].lower()]}月{int(m[4])}日 周{weekday} {hour:02}:{m[6]}'
    m=re.fullmatch(r'(Continued on Page|Continued from Page|From Page|Page|See Page) +([A-Z]?\d+(?:-\d+)?)\.?',t,re.I)
    if m:
        a=m[1].lower(); prefix='下转' if a.startswith('continued on') else '上接' if 'from' in a else '见'
        return prefix+m[2].upper()+'版'
    m=re.fullmatch(r"([A-Za-z’' ]+?) +([A-D]\d+(?:[-–]\d+)?)",t)
    if m and m[1].upper() in SECTIONS:return SECTIONS[m[1].upper()]+'  '+m[2]
    m=re.fullmatch(r'(.*?)(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY),?\s*(\w+) +(\d+),? +(\d{4})',t.upper())
    if m:
        months='JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER'.split()
        if m[3] in months:
            weekday='一二三四五六日'['MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY'.split().index(m[2])]
            prefix=m[1].replace('THE NEW YORK TIMES','').strip(' ·,|')
            sect=SECTIONS.get(prefix,prefix)
            return ('纽约时报  ' if 'TIMES' in m[1] else '')+(sect+'  ' if sect else '')+f'{m[5]}年{months.index(m[3])+1}月{m[4]}日  星期{weekday}'
    if credit:=image_credit(t,role):return credit
    if re.fullmatch(r'(www\.|https?://)\S+|[^ ]+@[^ ]+\.[a-z]+',t,re.I):return t
    return None
def normalize(zh,source):
    t=zh.strip().replace('\u200b','').replace('\ufeff','').replace('**','').replace('《《','《').replace('》》','》')
    t=re.sub(r'^(?:翻译(?:结果)?|译文|简体中文|中文翻译|翻译成中文)[：:]\s*','',t)
    t=re.sub(r'(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff，。、：？！])','',t)
    t=re.sub(r'(?<=[，。、：？！])\s+(?=[\u3400-\u9fff])','',t)
    t=re.sub(r'(?<=[\u3400-\u9fff，、。：；！？《“]) +(?=[a-zA-Z0-9])|(?<=[a-zA-Z0-9]) +(?=[\u3400-\u9fff，、。：；！？》”])','',t)
    t=re.sub(r'(?<=[\u3400-\u9fff])[,]\s*','，',t)
    t=re.sub(r'(?i)第?\s*([A-D][0-9]{1,2})\s*页',r'\1版',t)
    for a,b in [('川普','特朗普'),('英伟達','英伟达'),('埃尔尼诺','厄尔尼诺'),('英维达','英伟达'),('科隆姆','科洛姆')]:t=t.replace(a,b)
    t=' '.join(t.split())
    t=re.sub(r'(?<=\d) +(?=[年月日时天万亿岁%％])','',t)
    t=re.sub(r'(?i)\bU\.S\.(?=[\u3400-\u9fff])','美国',t)
    if (re.search(r'\bTitle VII\b',source) and re.search(r'(?i)\b(?:litigation|violation|lawsuit|discrimination)\b',source)
            and not re.search(r'(?i)\b(?:act|code|statute|civil rights|law)\b',source)):
        t=re.sub('(?:《[^《》]{1,20}法案?》的?)?《?第(?:七|7)[章条篇]》?', '第七章', t)
    if not source.endswith(('.','?','!',':','”','"')) and t.endswith('。') and len(source)<135:t=t[:-1]
    return restore_contacts(source,t)
def quality(s,t):
    flags=[]
    if not t or t.isspace():return ['空译文']
    if not re.search(r'[\u3400-\u9fff]',t) and len(re.findall('[a-zA-Z]',s))>5:flags.append('无中文')
    if re.search(r'(.{6,48})\1{2,}',t) or len(t)>max(100,len(s)*1.18):flags.append('疑似重复')
    if len(s)>60 and len(t)<len(s)*.165:flags.append('译文偏短')
    if len(s)>120 and len(t)>len(s)*.83:flags.append('译文偏长')
    if re.search('(?:注意只需要输出|无需额外解释|将以下文本|译文如下|以下是翻译|<｜|</?think>|作为一个语言模型|请提供需要|待译原稿|仅供核对的译名|同篇背景（|〖(?:背景信息|待翻译文本)〗|上一条消息[：:])',t):flags.append('额外说明')
    if len(re.findall(r'[A-Za-z]{4,}',t))>max(6,len(s)/35) or stray_words(t) and re.search(r'[\u3400-\u9fff]',t):flags.append('残留外文')
    if sorted(contacts(s))!=sorted(contacts(t)):flags.append('联系方式待核')
    if missing_years(s,t):flags.append('年份待核')
    return flags
def prefix(s):
    low=s.lower()
    glossary=dict(role_terms(s))
    for a,b in TERMS.items():
        if re.search(r'(?<![a-z])'+re.escape(a)+r'(?![a-z])',low) and not any(a in k for k in glossary):glossary[a]=b
    return ('参考下面的翻译：\n'+''.join(f'{a} 翻译成 {b}\n' for a,b in glossary.items())+'\n') if glossary else ''
def split_long(s,limit=820):
    result=[]
    while len(s)>limit:
        choices=[m.end() for m in re.finditer(r'[.!?;][”"]? +',s[:limit]) if m.end()>limit*.35]
        i=choices[-1] if choices else s.rfind(' ',int(limit*.6),limit)
        if i<0:i=limit
        result.append(s[:i].strip());s=s[i:].strip()
    return result+[s] if s else result
def context_for(blocks,b):
    if b['role'] not in ('title','sub') or len(b['src'])<10 or len(b['src'])>150:return ''
    x,y,X,Y=b['b'];em=b['em']
    options=[]
    for q in blocks:
        l,t,r,d=q['b']
        if q['role'] not in ('body','caption') or t<Y-em*.12 or t-Y>max(320,8*em) or len(q['src'])<105:continue
        if max(l,x)>=min(r,X) or not re.match(r'[A-Z“"‘]',q['src']):continue
        if any(k['role']=='title' and Y<=k['b'][1]<t and max(k['b'][0],l)<min(k['b'][2],r) for k in blocks):continue
        options.append((t-Y+.43*abs(l-x),q['src']))
    return min(options)[1][:300] if options else ''
def translate_text(model,s,role,context=''):
    fixed=literal(s,role)
    if fixed:return fixed
    if len(s)>820:return ''.join(translate_text(model,x,role) for x in split_long(s))
    attempts=[]
    for attempt in range(3):
        try:
            t=normalize(model.generate(s,prefix(s) if attempt<2 else '',retry=attempt==2,role=role,context=context if not attempt else ''),s)
        except ValueError:continue
        flags=quality(s,t)+term_warnings(s,t)
        if '额外说明' in flags:
            continue
        if role in ('title','sub') and len(t)>max(len(s)*.72,18):flags.append('标题偏长')
        if t:attempts.append((len(flags),t))
        if not flags or (flags==['无中文'] and len(s)<45 and s.isupper()):break
        if not context and attempt==0 and flags==['年份待核']:continue
    if not attempts or min(attempts)[0] and any(k in quality(s,min(attempts)[1]) for k in ['疑似重复','额外说明','译文偏短']):
        if len(s)>100:return ''.join(translate_text(model,x,role) for x in split_long(s,len(s)//2+2))
        if not attempts:
            if len(s)>36:return ''.join(translate_text(model,x,role) for x in split_long(s,len(s)//2+2))
            raise RuntimeError('模型连续返回空译文，请检查识别内容：'+s[:70])
    return min(attempts,key=lambda a:a[0])[1]

def across_pullquote(b,q,blocks):
    """A narrow display quote can separate two body columns in the same story."""
    a=b['b'];c=q['b'];em=b['em']
    unfinished=(b['src'].endswith('-') or (len(b['lines'])>=3 and len(q['lines'])>=2
        and re.search(r'\b(?:the|an|a|of|to|with|from|into)$',b['src']) and b['lines'][-1][2]>=a[2]-em))
    if not (unfinished and q['src'][0].islower() and not q.get('indent')
            and 5*em<c[0]-a[2]<19*em and c[1]<a[1]-em
            and abs(width(a)-width(c))<2*em):return False
    span=[r for r in blocks if a[2]-.3*em<r['b'][0]<c[0]-.5*em and
          c[1]-2*em<=r['b'][1]<a[3] and r['b'][2]<c[0]+.3*em]
    if (re.search(r'[a-z]{2,}-$',b['src']) and re.match(r'^[a-z]{3,}\b',q['src'])
        and b['lines'][-1][2]>a[2]-em and abs(q['em']-em)<.21*em and 1<=len(span)<=3
        and a[1]-c[1]>21*em and min(abs(c[1]-r['b'][1])for r in span)<em
        and all(r['role']in ('caption','body','sub')and width(r['b'])<.76*width(c)
                and re.search(r'[.!?]["”’\x27]*$',r['src']) and len(r['lines'])<=7 for r in span)
        and sum(r['b'][3]-r['b'][1]for r in span)<.24*(a[1]-c[1])):
        # Short, separated pull quotes can be labelled as body copy. Only
        # bypass them when a broken word resumes in an aligned column.
        return True
    return (any(r['role']in ('title','sub') and r['em']>em*1.35 and
                abs(c[1]-r['b'][1])<3*em and width(r['b'])<width(c)*.92 for r in span)
            and not any(r['role']in ('body','by','nav') for r in span))

def across_spacer(b,q,blocks,photos):
    """Bridge a wide gutter only when the geometry and sentence agree.
    Either a broken word crosses to the aligned neighbouring column,
    or two short columns flank a single picture of the same depth.
    """
    a=b['b'];c=q['b'];em=b['em'];distance=c[0]-a[2]
    if (24*em<=distance<55*em and c[1]<a[1]-em and not q.get('indent')
        and abs(width(a)-width(c))<1.6*em and abs(q['em']-em)<.12*em
        and re.search(r'[a-z]{2,}-$',b['src']) and re.match(r'^[a-z]{2,}',q['src'])
        and b['lines'][-1][2]>a[2]-em and any(
            0<g[0]-a[2]<em*1.55 and 0<c[0]-g[2]<em*1.55 and abs(c[1]-g[1])<em*1.2
            and g[3]-g[1]>em*8 for g in photos)):
        # A spread of photos with aligned credits can consume several entire columns.
        return not any(a[2]<(r['b'][0]+r['b'][2])/2<c[0] and c[1]<=r['b'][1]<a[3]
                       and r['role']in ('body','by','title','sub','nav') for r in blocks)
    if not (5*em<distance<24*em and c[1]<a[3]-em and not q.get('indent')
            and q['src'][0].islower() and abs(q['em']-em)<em*.15
            and abs(width(a)-width(c))<em*1.25 and len(b['lines'])>1 and len(q['lines'])>1
            and b['lines'][-1][2]>a[2]-1.6*em):return False
    if any(r not in (b,q) and a[2]<sum(r['b'][::2])/2<c[0]
           and r['b'][3]>c[1] and r['b'][1]<a[3] for r in blocks):return False
    if re.search(r'[a-z]{2,}-$',b['src']) and c[1]<a[1]-em:
        # A matching baseline at the base of the next column helps distinguish
        # a continuation from an unrelated article across a white gutter.
        return any(r['role']=='body' and abs(r['b'][0]-c[0])<em and abs(r['b'][3]-a[3])<em
                   and abs(r['em']-em)<em*.15 for r in blocks)
    if abs(c[1]-a[1])>.8*em or abs(c[3]-a[3])>.8*em:return False
    return any(abs(p[0]-a[2])<1.5*em and abs(c[0]-p[2])<1.5*em
               and abs(p[1]-a[1])<em and abs(p[3]-a[3])<em for p in photos)

def name_after_break(s,t):
    # A list of names may straddle a pull quote. A capital here is not the
    # start of a new sentence. 'Mc-' at the margin is another common case.
    return bool((re.search(r'(?:\band|\bor|,)\s*$',s) and
                 re.match(r'^(?:[A-Z][a-zéà-]+\s+){1,2}[A-Z][A-Za-z’\x27-]+\b',t))
                or (re.search(r'\bMc-$',s) and re.match(r'^[A-Z][a-z]{2,}\b',t)))

def across_inset(b,q,blocks,photos):
    """Interruptions by photos, captions and pull quotes resume in the same column first."""
    a=b['b'];c=q['b'];em=b['em']
    if q['indent'] or not .52*em<=c[1]-a[3]<85*em:return False
    if not q['src'][0].islower() and not name_after_break(b['src'],q['src']):return False
    if abs(a[0]-c[0])>1.4*em or abs(a[2]-c[2])>em*1.4:return False
    if b['lines'][-1][2]<a[2]-em*1.75 and not b['src'].endswith('-'):return False
    mid=(a[0]+a[2])/2
    inside=lambda box:box[0]<=mid<=box[2] and a[3]<=(box[1]+box[3])/2<=c[1]
    gap=[k for k in blocks if k is not b and k is not q and inside(k['b'])]
    if len(gap)==1 and gap[0]['role']=='title':
        # An inset quote inside one column, not a new multi-column heading.
        # Require an actual split word and a full-width continuation.
        k=gap[0]
        return bool(re.search(r'[a-z]{2,}-$',b['src']) and re.match(r'^[a-z]{2,}\b',q['src'])
            and len(q['lines'])>=2 and len(b['lines'])>=2 and q['lines'][0][0]<c[0]+.55*em
            and abs(q['em']-em)<.14*em and b['lines'][-1][2]>=a[2]-em
            and 1.3*em<k['em']<2.65*em and k['b'][0]>=a[0]-em and k['b'][2]<=a[2]+em
            and re.search(r'[.!?]["”’\x27]*$',k['src'])and len(k['lines'])>=2
            and k['b'][1]-a[3]>.65*em and c[1]-k['b'][3]>.65*em and c[1]-a[3]<em*18)
    if any(k['role'] in ('body','title','rubric','author','byline','by') for k in gap):return False
    if len(gap)==1 and gap[0]['role']=='sub':
        # A single-column standfirst boxed between rules often interrupts a sentence.
        k=gap[0]
        return (k['b'][0]>=a[0]-em and k['b'][2]<=a[2]+em and k['em']<em*2.2
                and k['b'][1]-a[3]>em and c[1]-k['b'][3]>em and c[1]-a[3]<em*23)
    # A new story can start with a headline to the left and its lead image here.
    if any(k['role'] in ('title','by','byline') and a[3]<k['b'][1]<c[1] and k['b'][0]<a[2] for k in blocks):return False
    return any(inside(box) for box in photos) or any(k['role'] in ('caption','quote','pull') for k in gap)

def _column_tail(b,blocks):
    """Narrow columns can look like a bold subheading or a long photo caption.
    Require an unfinished last line and a matching adjacent column of prose.
    """
    a=b['b'];e=b['em'];s=b['src']
    if not (b['role']=='sub' and len(b['lines'])>=2 and re.search(r'[a-z]{2,}-$',s)
            or b['role']=='caption' and len(b['lines'])>=9 and len(s)>170
            and re.search(r'\b(?:the|a|an|his|her|their|of|on|in|and|to)$',s)):return False
    return b['lines'][-1][2]>=a[2]-e and any(q['role']=='body' and not q.get('indent')
            and q['src'][0].islower() and len(q['lines'])>=3 and abs(q['em']-e)<e*.13
            and -.2*e<q['b'][0]-a[2]<e*2 and q['b'][1]<a[1]-2*e and abs(width(q['b'])-width(a))<1.5*e
            for q in blocks)

def connected(blocks,manual=None,separate=False,no_join=(),photos=(),chat=False):
    # Prefer vertical continuity across a floating photograph over an apparent column break.
    succ={};used=set()
    for pair in (manual or []):
        def find(k):
            if isinstance(k,int):return k
            return next((q['id'] for q in blocks if q['src'].startswith(k)),None)
        j,k=map(find,pair)
        if j and k and j!=k:succ[j]=k;used.add(k)
    body=[b for b in blocks if b['role']=='body' or _column_tail(b,blocks)]
    clues=any(re.search(r'\bPUZZLE BY\b|^ACROSS$|^DOWN$',b['src'],re.I) for b in blocks)
    # Many short messages without terminal punctuation are usually independent.
    if separate:body=[]
    elif chat:
        # Allow an introductory article to wrap before a transcript, but never
        # splice two bubbles, senders or quoted messages.
        body=[b for b in body if len(b['lines'])>=2 and width(b['b'])>17*b['em'] and
              len(b['src'])>48 and not re.search(r'\b\d\d?:\d\d\b',b['src'])]
    elif sum(len(q['src'])<67 and not q['src'].endswith(('.', '?','!')) for q in body)>max(32,len(body)*.37):body=[]
    for b in body:
        a=b['b'];em=b['em'];s=b['src']
        if any(s.startswith(v) for v in no_join):continue
        honor=bool(re.search(r'\b(?:Mr|Ms|Mrs|Dr|Prof|Gen|Sen|Rev|Gov|Sgt|Jr|St)\.$',s))
        if b['id'] in succ or len(s)<13 or not honor and re.search(r'(?:[.?!:;…]["”’\x27)\]]*|PAGE \S+|\b\S+\.(?:com|net|org|edu)\b\S*)$',s,re.I) or s.isupper():continue
        if clues and re.match(r'^\d{1,3}(?:\s|[“"])',s):continue
        organization=bool(re.search(r'\b(?:Department|Committee|Council|Association|University|Agency|Administration|Company)$',s))
        if len(s)<70 and not s.endswith('-') and not organization:
            words=re.findall(r'\b[A-Za-z]+\b',s)
            if s.istitle() or (len(words)>2 and sum(t.istitle() for t in words)>=len(words)*.6 and not re.search(r'\b(?:the|a|an) [A-Z][a-z]+[^.]*, [A-Z][a-z]+$',s)):continue
        candidates=[]
        for q in body:
            c=q['b'];t=q['src']
            if q['id']==b['id'] or q['id'] in used or q['id'] in succ and succ[q['id']]==b['id'] or abs(q['em']-em)>em*.32:continue
            same=(abs(a[0]-c[0])<em*1.7 or abs(a[2]-c[2])<em) and -.24*em<=c[1]-a[3]<em*.52
            if (not same and -.38*em<=c[1]-a[3]<-.24*em and abs(a[0]-c[0])<em and
                abs(a[2]-c[2])<em and len(s)>60 and re.match(r'^\((?:18|19|20)\d{2}\)[.,]',t)):
                same=True
            if not same and across_inset(b,q,blocks,photos):same=True
            if s.endswith('-') and t[0].islower() and abs(a[0]-c[0])<em and 0<=c[1]-a[3]<13*em and not any(k['role']=='title' and a[3]<k['b'][1]<c[1] and k['b'][0]<a[2] and k['b'][2]>a[0] for k in blocks):same=True
            col=-.25*em<=c[0]-a[2]<=em*5 and c[1]<a[3]-em and (width(c)>.4*width(a) or len(q['lines'])<=1) and width(c)<width(a)*1.65
            if not col and not same:col=across_pullquote(b,q,blocks)
            if not col and not same:col=across_spacer(b,q,blocks,photos)
            if not same and not col:continue
            if col and q['indent']:continue
            if q['role']!='body' or b['role']!='body' and not col:continue
            if chat and not (col and len(s)>91 and t[0].islower() and re.search(r'\b(?:with|the|a|an|and|to|of|from)$',s)
                    and abs(width(a)-width(c))<1.6*em and abs(q['em']-em)<em*.15):continue
            if clues and re.match(r'^\d{1,3}(?:\s|[“"])',t):continue
            if col and re.search(r'\b([a-z]{2,})$',s) and s.split()[-1].lower()==t.split()[0].lower():continue
            if col and t[0].isupper() and any(r['role'] in ('rubric','title','sub') and
                    -.2*em<=c[1]-r['b'][3]<.65*em and c[0]-em<r['b'][0]<c[2]
                    and r['b'][2]<c[2]+em for r in blocks):continue
            if col and not s.endswith('-') and len(s)<140 and len(re.findall(r'\b[A-Z][a-z]*',s))>=5 and (
                  s.count(',')>=4 or t[0].islower() and b['lines'][-1][2]-b['lines'][-1][0]<.78*width(a)):continue
            split_name=((col or same) and not q['indent'] and (name_after_break(s,t) or honor and re.match(r'^[A-Z][a-z]',t) or
                        re.search(r'\b[A-Z][a-z]{2,}$',s) and re.match(r'^[A-Z][a-z]{2,}(?:[,.]| (?:has|had|is|was|will|are|were|said|in|on|at|and)\b)',t)))
            aside=(same and not q['indent'] and abs(a[0]-c[0])<em and -.38*em<=c[1]-a[3]<.52*em
                   and (bool(re.match(r'^[—–]\s*[a-z].{2,90}[—–]',t)) or
                        bool(re.search('[—–]',s[-46:]) and re.match(r'^[—–]\s*[a-z]',t)) or
                        bool(re.match(r'^\((?:18|19|20)\d{2}\)[.,]',t)and len(s)>60)))
            capital=(col and not q.get('indent') and b['lines'][-1][2]>a[2]-1.6*em and
                     re.search(r'\b(?:on|in|of|at|an|a|to|from)$',s) and
                     re.match(r'^(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b|[A-Z][a-z]+(?: [a-z]+)?[.,]|[A-Z][a-z]+ \d{4}\b)',t))
            if not (t[0].islower() or t[0].isdigit() and not same or split_name or aside or capital or (t[0].isupper() and len(t)>18 and not q['indent'] and re.match(r'^(?:Mr\.|Ms\.|Mrs\.|Dr\.|[A-Z][a-z]+ [A-Z]|Ukraine |Soviet |China |Russia )',t))):continue
            if col and (re.search(r'(?:[, ](?:above|below|left|right),|clockwise)',t[:95]) or re.search(r'\b[A-Z]{3,}$',s)):continue
            if col and any(r['role'] in ('title','sub','rubric') and c[1]<r['b'][1]<a[1] and r['b'][0]<a[0]+em*1.5 and r['b'][2]>a[0] and r['b'][2]>c[0] for r in blocks):continue
            if col and any(abs(r['b'][0]-c[0])<em*1.75 and -.36*em<=c[1]-r['b'][3]<.7*em for r in body if r!=q):continue
            if col and any(abs(r['b'][0]-a[0])<em*1.75 and -.36*em<=r['b'][1]-a[3]<.65*em for r in body if r!=b):continue
            score=0 if same else abs(c[0]-a[2]-em)+(c[1]-a[3])*.004+25
            if not t[0].islower() and not (same and split_name):score+=40
            candidates.append((score,q['id']))
        if candidates:
            chosen=min(candidates)[1]
            succ[b['id']]=chosen;used.add(chosen)
    table={b['id']:b for b in blocks}
    done=set()
    for k in sorted(table,key=lambda n:n in used):
        if k in done:continue
        group=[]
        while k in table and k not in done:
            group.append(table[k]);done.add(k)
            k=succ.get(k)
        yield group
def divide(t,sizes):
    if len(sizes)==1:return [t]
    if len(t)<len(sizes):return []
    result=[]
    for n,s in enumerate(sizes[:-1]):
        target=round(len(t)*s/max(1,sum(sizes[n:])))
        limit=len(t)-(len(sizes)-n-1)
        def score(j):
            p=abs(target-j)
            if t[j-1] in '，。！？：”）—；、':p-=min(7,target*.25)
            if t[j] in '，。！？：”）；、' or t[j-1] in '（“《' or (t[j].isascii() and t[j-1].isascii()):p+=8
            return p
        i=min(range(1,limit+1),key=score)
        result.append(t[:i].strip());t=t[i:]
    return result+[t.strip()]
def jobs_for(work,page,frames):
    """Share column, caption, financial label and dialogue boundaries across backends."""
    rule=file_rules(work,page)
    blocks=frames['blocks']
    chat=conversation_ids(blocks,frames.get('base',20))
    markets=markets_page(blocks)
    for group in connected(blocks,rule.get('joins',[]),rule.get('separate',False),rule.get('no_join',()),frames.get('photos',()),bool(chat)):
        s=join_text([b['src'] for b in group]);role=group[0]['role']
        if len(group)>1 and role in ('caption','sub') and _column_tail(group[0],blocks):role='body'
        if len(group)==1 and group[0].get('auto_cell'):
            # A place named Reading is not an instruction. Short city names
            # get the table context, not a neighbouring article or a chat.
            cell=group[0]
            role='weather' if cell['auto_cell']in ('天气图例','天体时刻','地区','表头')else 'small'
            yield group,s,role,cell.get('context','')
        elif markets and len(group)==1 and market_label(s):
            group[0]['market_label']=True
            yield group,s,'market',''
        elif len(group)==1 and group[0]['id'] in chat:
            yield group,s,'dialogue',dialogue_context(blocks,group[0],chat)
        else:yield group,s,role,context_for(blocks,group[0])

def key_for(s,role,context=''):return hashlib.sha256((VERSION+'\n'+role+'\n'+s+'\n'+context).encode()).hexdigest()
class Translations:
    def __init__(self,work):
        use_glossary(work)
        self.db=sqlite3.connect(work/'translations.sqlite3',timeout=20)
        self.db.execute('CREATE TABLE IF NOT EXISTS mt (k TEXT PRIMARY KEY, src TEXT, zh TEXT, flags TEXT)')
        self.work=work
    def close(self):self.db.close()
    def lookup(self,s,r,context=''):
        fixed=literal(s,r)
        if fixed:return fixed
        a=self.db.execute('SELECT zh FROM mt WHERE k=?',(key_for(s,r,context),)).fetchone()
        return a[0] if a else None
    def save(self,s,r,t,context=''):
        self.db.execute('INSERT OR REPLACE INTO mt VALUES (?,?,?,?)',(key_for(s,r,context),s,t,'/'.join(quality(s,t))))
        self.db.commit()
    def page(self,page,frames,model,progress=lambda x,y:None,stopped=lambda:False):
        total=len(frames['blocks']);n=0
        jobs=list(jobs_for(self.work,page,frames))
        def apply(group,s,t):
            nonlocal n
            chunks=divide(t,[len(x['src']) for x in group])
            if len(chunks)!=len(group) or not all(chunks):raise ValueError('分栏文本为空')
            for b,zh in zip(group,chunks):
                b['zh']=zh;b['flags']=quality(s,t)
                if len(group)>1:b['chain']=[r['id'] for r in group]
                if b['conf']<.83:b['flags'].append('识别待核')
            n+=len(group);progress(n,total)
        pending=[]
        for group,s,role,ctx in jobs:
            t=self.lookup(s,role,ctx)
            if t:apply(group,s,t)
            else:pending.append((group,s,role,ctx))
        if pending:
            if model is None:raise LookupError('缺少译文')
            with ThreadPoolExecutor(model.slots) as pool:
                def task(s,role,ctx):
                    if stopped():return None
                    return translate_text(model,s,role,ctx)
                futures={pool.submit(task,s,r,ctx):(g,s,r,ctx) for g,s,r,ctx in pending}
                for f in as_completed(futures):
                    if stopped():raise InterruptedError()
                    group,s,r,ctx=futures[f];t=f.result()
                    if not t:raise InterruptedError()
                    self.save(s,r,t,ctx)
                    apply(group,s,t)
        store(self.work/'zh'/f'{page:03}.json',frames)
        return frames
if __name__=='__main__':
    import sys
    from scan import digest
    work=CACHE/digest(next(ROOT.glob('*.pdf')))[:16]
    for p in map(int,sys.argv[1:]):
        rule=file_rules(work,p)
        fr=read(work/'frames'/f'{p:03}.json')
        for g in connected(fr['blocks'],rule.get('joins'),rule.get('separate'),rule.get('no_join',()),fr.get('photos',())):
            if len(g)>1:print(p,[b['id'] for b in g],g[0]['src'][-40:],'<->',g[1]['src'][:44])
