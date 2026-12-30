"""Evidence-based alerts for already translated, unreviewed newspaper text.

These checks never modify either wording or a cached translator response.
They need the surrounding issue for source attribution and the unbroken
paragraph for figures that span two newspaper columns.
"""
import re
import unicodedata
from decimal import Decimal

_DIGIT=r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
_VALUE=re.compile(r'(?<![\d.])('+_DIGIT+r')(?!\d|\.\d)')
_EN=re.compile(r'(?<![\d.])('+_DIGIT+r')\s*[- ]?\s*(?:%|per[ -]?cent\b|pct\b)',re.I)
_ZH=re.compile(r'(?<![\d.])('+_DIGIT+r')\s*%|百分之\s*('+_DIGIT+r')')
# Alternatives can be legitimate conversions or one unit can apply to a
# whole list. Only diagnose a unit that occurs on one side exclusively.
_MEASURE=re.compile(r'[%‰]|\b(?:percent\w*|per[ -]+cent\w*|pct|bps?|basis[- ]points?|(?:quarter|half)[- ]?points?|'
                    r'percentage[- ]?points?|ratio|fraction|proportion|half|quarters?|thirds?|fifths?|tenths?|'
                    r'doubl(?:e|ed|es|ing)|tripl(?:e|ed|es|ing)|out of|per (?:100|hundred))\b|\d\s*[/∶:]\s*\d',re.I)
_EQUIVALENT=re.compile(r'[%‰]|百分点|百分之|基点|个点|[零一二三四五六七八九十\d]成|分之|一半|倍|翻番|全部|全额')
def _amount(m):
    return Decimal((m[1] or m[2]).replace(',',''))
def _one_time(text):
    seen=set();repeated=set()
    for m in _VALUE.finditer(text):
        n=_amount(m)
        if n in seen:repeated.add(n)
        seen.add(n)
    return seen-repeated

def percentage_cues(src,zh):
    if not (re.search(r'\d',src) and re.search(r'\d',zh)):return []
    left,right=(unicodedata.normalize('NFKC',text)for text in (src,zh))
    dest=list(_ZH.finditer(right))
    if dest and not _MEASURE.search(left):
        plain=_one_time(left)
        for m in dest:
            if _amount(m) in plain:
                return [f'{m[1] or m[2]} 的百分号在原文中未找到']
    elif not dest and not _EQUIVALENT.search(right):
        base=list(_EN.finditer(left))
        if base:
            plain=_one_time(right)&_one_time(left)
            for m in base:
                if _amount(m) in plain:
                    return [f'{m[1]} 的百分号可能漏译']
    return []

# Each entry requires a bilingual running head on this exact page, plus
# an explicit reference to the competing publication in the target text.
_PAPERS=(
    ('NEWYORKTIMES','纽约时报','The Times','泰晤士报',r'London|Britain|British|U\.?K\.?|England|Sunday Times|Times of|Times Higher|Times Square|News UK'),
    ('WASHINGTONPOST','华盛顿邮报','The Post','纽约邮报',r'New York|N\.?Y\.?|Manhattan|Murdoch|Post Malone'),
    ('NEWYORKPOST','纽约邮报','The Post','华盛顿邮报',r'Washington|D\.?C\.?|Bezos|Post Malone'),
)
def paper_cues(blocks):
    heads=[(b,re.sub('[^A-Z]','',b['src'].upper()))for b in blocks if
           b.get('role')=='running' and b.get('zh') and not b.get('retain')]
    matched=[(b,name,short,other,exceptions) for tag,name,short,other,exceptions in _PAPERS
             for b,en in heads if en.removeprefix('THE').startswith(tag) and name in b['zh']]
    if len(matched)!=1:return
    h,expected,short,other,exceptions=matched[0]
    alias=re.compile(r'\b'+re.escape(short).replace(r'\ ',r'\s+')+r'\b',re.I)
    for b in blocks:
        if b.get('reviewed') or b.get('retain') or b.get('manual') or b.get('linked_page') or b.get('chain'):continue
        if b['id']==h['id'] or other not in b.get('zh',''):continue
        src=' '.join(b['src'].split())
        if not alias.search(src) or re.search(r'\b(?:'+exceptions+r')(?=\W|$)',src,re.I):continue
        item=dict(src=short,form=expected,block=h['id'],kind='publication')
        refs=b.setdefault('variants',[])
        if item not in refs:refs.append(item)
        label='报刊简称与页眉可能不符'
        if label not in b.setdefault('flags',[]):b['flags'].append(label)
