"""Read-only equivalents for common English and Chinese news quantities.

These helpers make comparisons. They never change any wording in the printed edition.
"""
from __future__ import annotations
import re

_DECADE=re.compile(r'(上世纪|20世纪|本世纪|21世纪)\s*(?:([一二三四五六七八九])([一二三四五六七八九])?十|([1-9]0))\s*年代')
_DIGITS='零一二三四五六七八九'
_COUNT=dict(zip('one two three four five six seven eight nine ten eleven twelve'.split(),range(1,13)))
_COUNT['a']=1
_MEASURE=re.compile(r'\b('+'|'.join(_COUNT)+r')[- ]+(thousand|million|billion|trillion|dozen)\b',re.I)
_TIME=re.compile(r'(?<!\d)(1[0-2]|0?[1-9])(?:[:：]([0-5]\d))?\s*([ap])\.?\s*m\.?(?!\w)',re.I)
_CLOCK=re.compile(r'(?<!\d)([01]?\d|2[0-3])[:：]([0-5]\d)(?!\d)')
_CHINESE_CLOCK=re.compile(r'(凌晨|早上|上午|中午|下午|傍晚|晚上|晚间|夜里|晚|早)?(?<!\d)(1[0-2]|[0-9])(?:点|时)(?:([0-5]?\d)分|半|(?![钟数速点\d]))')
_SEASON=re.compile(r'(?<!\d)((?:19|20)\d\d)\s*[-–—]\s*(\d{2})(?!\d|[-/]\d)')
def season(m):
    y=int(m[1])
    if (y+1)%100!=int(m[2]):return m[0]
    return f'{y} 至 {y+1}'
def decades(m):
    century='19' if m[1] in ('上世纪','20世纪') else '20'
    nums=[m[4]] if m[4] else [str(_DIGITS.index(i)*10) for i in (m[2],m[3]) if i]
    return ' '.join(century+t+'年代' for t in nums)

def dates(s,english):
    # Do not expand loose '90s when the original does not specify the century.
    s=_SEASON.sub(season,s)
    if english:return s
    s=_DECADE.sub(decades,s)
    return re.sub(r'(?:本世纪|21世纪|新世纪)(?:头十年|第一个十年)','2000年代',s)

_YEAR=re.compile(r'(?<!\d)(?:1[789]\d\d|20\d\d)(?!\d)')
def missing_years(src,zh):
    return set(_YEAR.findall(dates(src,True)))-set(_YEAR.findall(dates(zh,False)))

def clock_time(m):
    h=int(m[1])%12+(12 if m[3].lower()=='p' else 0)
    return f'{h:02}:{m[2] or "00"}'
def cn_clocks(text):
    prev=None
    def replace(m):
        nonlocal prev
        part=m[1];h=int(m[2]);minutes=int(m[3] or (30 if m[0].endswith('半') else 0))
        if not part and not m[3] and not minutes:return m[0]
        if part in ('凌晨','早上','上午','早'):h%=12
        if part in ('下午','傍晚','晚上','晚间','夜里','晚'):h=h%12+12
        if part=='中午' and 0<h<4:h+=12
        if part in ('夜里','晚上') and h==12:h=0
        # "傍晚6时30分……6时50分" retains the same hour in a short passage.
        if not part and prev and m.start()-prev[0]<80 and h+12==prev[1]:h+=12
        prev=(m.end(),h)
        return f'{h:02}:{minutes:02}'
    return _CHINESE_CLOCK.sub(replace,text)

def equivalents(s,english):
    s=dates(s,english)
    if english:
        s=_TIME.sub(clock_time,s)
        s=_MEASURE.sub(lambda m:str(_COUNT[m[1].lower()]*12) if m[2].lower()=='dozen' else str(_COUNT[m[1].lower()])+' '+m[2],s)
        s=re.sub(r'\bhalf (?:a |one )?percentage point\b','0.5 pp',s,flags=re.I)
        s=re.sub(r'\ba quarter (?:of )?a percentage point\b','0.25 pp',s,flags=re.I)
        s=re.sub(r'\bCOVID[- ]?19\b','COVID',s,flags=re.I)
    else:
        s=cn_clocks(s)
        s=re.sub(r'(?<=\d)(?:多|余)(?=[万亿])','',s)
        s=re.sub(r'(?<=\d)千(?=[卡瓦米克])',' ',s)
        s=re.sub(r'(?<![一二三四五六七八九十百千万亿\d])([一二三四五六七八九])成(?![语就绩功长名员本分色立熟果交套])',lambda m:str(_DIGITS.index(m[1])*10)+'%',s)
        s=s.replace('百分之百','100%').replace('新冠病毒病（COVID-19）','新冠病毒病').replace('COVID-19','COVID')
        if re.search(r'打击率|上垒率|长打率|安打率',s):
            s=re.sub(r'(?<!\d)(\d)成(\d\d)(?!\d)',r'0.\1\2',s)
    return s

def clock_values(s):
    # A single deadline can apply to several observations in the Chinese sentence.
    return {(int(h),int(m)) for h,m in _CLOCK.findall(s)}

_MULTIPLIER=re.compile(r'\b(double|triple|quadruple)(?:d|s)?\b(?![- ](?:down|as|play|header|threat|digit|jump|agent|team|room|standard|role)\b)|'
                       r'\b(twice|three times|four times)\s+(?:the|as|what|that|more)\b|'
                       r'\b(two|three|four|five|six|seven|eight|nine|ten|\d{1,2})-?fold\b',re.I)
_CH_FACTORS=re.compile(r'(?:(翻(?:了|上|上了)?)([一二两三四五六七八九十1-9])番|'
                       r'(?:(增加|增长|上涨|上升|多|提高)(?:了)?)?(?<![\d.])([一二两三四五六七八九十]|\d{1,2})倍|翻番|翻倍|加倍)')
def multiplier_mismatch(src,zh):
    if not re.search('番|倍',zh):return False
    target=set()
    for m in _MULTIPLIER.finditer(src):
        if m[1]:target.add({'double':2,'triple':3,'quadruple':4}[m[1].lower()])
        elif m[2]:target.add({'twice':2,'three times':3,'four times':4}[m[2].lower()])
        else:target.add(int(m[3])if m[3].isdigit()else _COUNT[m[3].lower()])
    if not target:return False
    observed=set()
    zh=re.sub(r'(?<=番)(或|到|至|甚至)(?=[一二两三四五六七八九十1-9]番)',r'\1翻',zh)
    for m in _CH_FACTORS.finditer(zh):
        digit=m[2] or m[4]
        if not digit:observed.add(2);continue
        k=int(digit) if digit.isdigit()else ('零一二三四五六七八九十'.index(digit.replace('两','二')))
        # 翻两番 = 4x. 增长了两倍 = 3x. 增长至两倍 = 2x.
        observed.add(2**k if m[1] else k+1 if m[3] else k)
    return bool(observed-target)

def unit_risks(src,zh):
    flags=[]
    if multiplier_mismatch(src,zh):flags.append('倍数待核')
    if re.search(r'\d',src) and re.search(r'\d',zh):
        if _TIME.search(src):
            left=clock_values(_TIME.sub(clock_time,src))
            right=clock_values(cn_clocks(zh))
            if left and right and left!=right:flags.append('时刻待核')
        # A percentage and a percentage-point change are different units.
        if re.search(r'\d\s*(?:%|percent\b|per cent\b)',src,re.I) and not re.search(r'\b(?:percentage[- ]?points?|basis[- ]?points?)\b',src,re.I):
            if re.search('个?百分点|个?基点',zh) and not re.search('[%％]|百分之',zh):flags.append('百分比单位待核')
        # Check explicit currency changes only, avoiding headlines with conversions
        # or dollars that are not US dollars.
        currencies=[(r'\b(?:US[D]?|U\.S\.)\s*\$|\b(?:USD|U\.S\. dollars?)\b','美元|美金|US\\$|USD'),
                    (r'€|\b(?:euros?|EUR)\b','欧元|€|EUR'),(r'£|\b(?:British pounds?|GBP)\b','英镑|£|GBP'),
                    (r'\b(?:CNY|renminbi|yuan)\b','人民币|元人民币|CNY'),(r'\b(?:Japanese yen|JPY)\b','日元|日圆|JPY')]
        a={i for i,(pat,_)in enumerate(currencies) if re.search(pat,src,re.I)}
        b={i for i,(_,pat)in enumerate(currencies) if re.search(pat,zh,re.I)}
        if len(a)==len(b)==1 and a!=b:flags.append('币种待核')
    return flags
