"""Source-grounded ambiguity checks shared by the print audit and optional cloud retries.
No access to documents, edition dictionaries, answers, credentials or the filesystem.
"""
import re

def context_hints(source,role='body'):
    # Keep contextual hints general. In particular, never supply an article's names or an expected answer.
    s=source.replace('’',"'")
    hints=[]
    if role=='dialogue':
        short={'rq':'real quick','rn':'right now','tn':'tonight','tmrw':'tomorrow',
               'idk':"I don't know",'nvm':'never mind','omw':'on my way','brb':'be right back'}
        for word,meaning in short.items():
            if re.search(r'\b'+word+r'\b',s):hints.append(word+' 是 '+meaning+' 的短信缩写。')
    if re.search(r"(?i)\bborn (?:into slavery|enslaved|a slave)\b",s):
        hints.append('短语表达出生时的法律身份，并非出生的年代。')
    if re.search(r"(?i)\b(?:in (?:his|her|their)|in the) (?:early|mid|late)[ -]?(?:teens|[2-9]0s)\b",s):
        hints.append('年龄段是约数，不能推断具体岁数。')
    if re.search(r"(?i)\b(?:story|account|stance|position|insist(?:ed|s)?|maintain(?:ed|s)?|said|claim(?:ed|s)?)\b[^.!?]{0,65}\b(?:it's not|it isn't|wasn't|isn't|was not|is not|not) true\b",s):
        hints.append('注意转述中否定句的主语、引述范围和观点归属。')
    if re.search(r'(?i)\b(?:car|cars|driving|driver|crashed|wrecked|vehicle|vehicles|accident)\b',s) and re.search(r'(?i)\binsurance\b',s):
        hints.append('insurance 指保险合同或保费。')
    return hints[:4]

def caution(src,zh,role='body'):
    s=src.replace('’',"'")
    flags=[]
    if (re.search(r"(?i)\b(?:in (?:his|her|their)|in the) (?:early|mid|late)[ -]?teens\b",s) and
        not re.search(r'\b1[0-9]\b',s) and re.search(r'(?:未满|不到|刚满|刚过|仅有|尚不满|年仅|正好|恰好|刚好|只有|已满)?(?:1\d|十[一二三四五六七八九])岁(?!左右|上下|前后|到|至|或)',zh)):
        flags.append('年龄范围待核')
    if (re.search(r"(?i)\b(?:story|account|stance|position|insist(?:ed|s)?|maintain(?:ed|s)?|said|claim(?:ed|s)?)\b[^.!?]{0,65}\b(?:it's not|it isn't|wasn't|isn't|was not|is not|not) true\b",s)
        and re.search(r'(?:(?:他|她|他们|她们).{0,7}(?:说的|讲的|说法|说辞|所说|故事|言论|陈述|证词).{0,11}(?:不对|假|撒谎|谎言|谎话|不真|不属实|不实|编造)|(?:他|她)一直在撒谎)',zh)):
        flags.append('转述立场待核')
    if (re.search(r'(?i)\b(?:car|cars|driving|driver|wrecked|crash(?:ed)?|vehicle|vehicles|accident)\b',s) and
        re.search(r'(?i)\binsurance\b',s) and re.search('保险起见|保险为[上好]|以防万一|出于保险',zh) and
        not re.search('车险|保险费|保单|保费|保险公司|车辆保险',zh)):
        flags.append('保险含义待核')
    if re.search(r"(?i)\bborn (?:into slavery|enslaved|a slave)\b",s) and re.search('奴隶制(?:度)?(?:时代|时期|年代|社会|下)|实行奴隶制',zh) and not re.search(r'为奴|身为奴隶|就是奴隶|奴隶出身',zh):
        flags.append('身份待核')
    if role=='dialogue':
        if re.search(r'(?i)\b(?:rq|tn|tmrw|rn|idk|nvm)\b',s) and re.search(r'(?i)(?<![a-z])(?:rq|tn|tmrw|rn|idk|nvm)(?![a-z])',zh):
            flags.append('聊天缩写待核')
        if s.lower().strip('.!? ') in ('copy','copy that') and re.search('复制|复印|副本|抄录',zh):
            flags.append('应答语待核')
    return flags
