"""Small, deterministic, bilingual copy-editing checks on unedited text.

An alert is a reason to compare with the source. It must not decide which
person, city or company is meant or silently rewrite a quotation.
"""
import re

def editorial_cues(src,zh,role):
    s=' '.join(src.replace('’',"'").split())
    z=re.sub(r'\s+','',zh)
    result=[]
    if (re.search(r'(?<!\d)\d{8}[.-]\d{3}[.-]\d{4}(?!\d)',s)
            and re.search(r'(?<!\d)\d{8}[.-]\d{3}[.-]\d{4}(?!\d)',z)):
        result.append('邮编与电话可能相连')
    if role in ('caption','body','dialogue','sub','title'):
        if (re.search(r"(?i)\b(?:I(?:'m| (?:am|was))|we(?:'re| (?:are|were))) (?:often |now |generally |widely |still |also )?(?:seen|perceived|viewed|regarded|treated|considered) as\b",s)
                and re.search('(?:在我(?:们)?(?:眼里|心中|看来)|我(?:们)?(?:自己)?(?:认为|觉得|自认))[，、：]?(?:我|自己)',z)
                and not re.search(r"(?i)\b(?:in (?:my|our) (?:opinion|eyes|view)|I (?:think|feel|consider|believe)|we (?:think|feel|consider|believe))\b",s)):
            result.append('他人评价与自述待核')
        if (re.search(r'(?i)\b(?:youngest|oldest|eldest)\b.{0,108}?\bto (?:enter|reach|arrive|come|leave|move|graduate|win|qualify|serve|join|become)\b',s)
                and re.search(r'最早|最先|最晚|最后一[名个位批]|头一个|第一[个位名]',z)
                and not re.search(r'(?i)\b(?:first|last|earliest|latest|also the|before|after|prior to)\b',s)):
            result.append('年龄与先后顺序待核')
        if (re.search(r'(?i)\b(?:dwellings?|houses?|buildings?|homes?|properties|businesses|apartments?) (?:were |had been |have been )?(?:burned|burnt)\b(?! (?:down|to the ground|out))',s)
                and re.search(r'(?:房|屋|宅|家|公寓|建筑|楼|店|栋|幢).{0,7}(?:烧毁|焚毁|夷为平地|化为灰烬)',z)
                and not re.search(r'(?i)\b(?:destroyed|devastated|leveled|gutted|lost|razed|ruined|to ashes|nothing left)\b',s)):
            result.append('受损程度待核')
    if role=='caption':
        # In "A, right, greets B", the comma-delimited word locates A
        # within an image. Do not split it into its own named photograph.
        for side,ch in [('right','右'),('left','左')]:
            if (re.search(r"[A-Z][\w.'’\-]+, "+side+r", [a-z]",s)
                    and re.search(r'[；;。]'+ch+r'(?:边|侧)?图[：:，]',z)
                    and not re.search(r'(?i)(?:^|[.!?;] )(?:at |on the )?'+side+r'(?: photo)?:',s)):
                result.append('人物位置可能误作分图')
                break
    if (role in ('title','sub','body','caption')
            and re.search(r'\bloose (?:pucks?|balls?)\b',s,re.I)
            and re.search('松散的?(?:冰球|篮球|足球|橄榄球|球)(?!队|员|迷|场)',z)):
        result.append('争球术语待核')
    if (role=='dialogue' and re.search(r'(?i)\b(?:rn|rq|brb|idk|nvm|omw)\b',s) and
            re.search(r'(?i)\b(?:real quick|right now|be right back|I don.t know|never mind|on my way)\b',zh)):
        result.append('聊天缩写释义未译')
    return result
