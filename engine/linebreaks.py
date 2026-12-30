"""Adjust awkward line endings after measuring the type. No new lines or smaller text."""
import re
from typeset import (measure,ink,atom_edges,group_edges,short_ending,
                    FORBID_END,FORBID_START)
from spacing import CJK,tighten
_NUMBER=r'\d+(?:,\d{3})*(?:\.\d+)?'
_UNITS=(r'(?:人次|场次|公里|英里|公斤|平方|美元|元钱|英镑|港元|百分点|个基点|小时|分钟|赛季|世纪|'
        r'个月|年前|年以来|年来|人队|[人场名家项例次所位架支枚颗本种部段宗天张辆笔款周年岁股间座只幅个届局斤吨票套页条栋份日台对])')
_GROUP=re.compile(r'(?<![\d.])'+_NUMBER+r'(?:[—–至]'+_NUMBER+_UNITS+r'?|'+_UNITS+r')')
_DOT=re.compile(r'(?<=[\u3400-\u9fff])·(?=[\u3400-\u9fff])')

def hazards(text):
    marks={}
    for m in _DOT.finditer(text):
        marks[m.start()]=marks[m.end()]='name'
    for m in _GROUP.finditer(text):
        kind='range' if re.search('[—–至]',m[0]) else 'quantity'
        for i in range(m.start()+1,m.end()):marks[i]=kind
    return marks

def offsets(text,rows):
    pos=0;cuts=[]
    for row in rows:
        while pos<len(text) and text[pos].isspace():pos+=1
        if not text.startswith(row,pos):return []
        pos+=len(row)
        cuts.append(pos)
    return cuts if pos==len(text) else []

def improve(block):
    """Use a small dynamic program only on paragraphs with a split protected group.

    Reuse the measured sizes and baselines. Respect a manual newline, an inset,
    a change of typeface, or a short final line which cannot be improved safely.
    """
    rows=block.get('runs',[])
    text=block.get('zh','')
    if (len(rows)<2 or len(rows)>90 or '\n'in text or not CJK.search(text)
        or block.get('role')not in ('body','caption','small','title','sub')
        or any(block.get(k) for k in ('manual','auto_cell','table_label','retain','inline_label','tracking_applied',
                                       'drop','wrap','heading_lines','tail_lines'))):return
    marks=hazards(text)
    if not marks:return
    ends=offsets(text,[r[0] for r in rows])
    if not ends or all(e not in marks for e in ends):return
    if block.get('question_lines'):
        # Leave the opening question and its face alone. The same rules
        # can apply to the homogeneous answer after this fixed break.
        k=next((i for i,r in enumerate(rows) if r[4]=='Song'),0)
        if not k or any(r[4]!='Strong' for r in rows[:k]):return
        rest=dict(block,question_lines=0,runs=rows[k:],zh=text[ends[k-1]:].lstrip())
        trial=improve(rest)
        if not trial:return
        following,forced=trial
        a=rows[k-1];b=following[0]
        if a[2]+ink(a[4],a[0])[1]*a[3] > b[2]-ink(b[4],b[0])[0]*b[3]-.02*b[3]:return
        return rows[:k]+following,{i+k:v for i,v in forced.items()}
    size,face=rows[0][3:5]
    if face not in ('Song','Strong','Hei','Sans') or size<=0 or any(r[3]!=size or r[4]!=face for r in rows):return
    borders=block['frame']
    align=block.get('align','left')
    if align!='left' and block.get('indent'):return
    atoms=atom_edges(text,face);groups=group_edges(text,face)
    strong=block['role'] in ('title','sub')
    # Candidate cuts stay close to the initial layout. Use true glyph ink and
    # reject a change that would move a baseline or reach into another line.
    mean=measure(face,text)/len(rows)+.7 if strong else 0
    states={0:(0,0,[],{})}
    for j,old in enumerate(ends):
        string,x,y,_,_,_,oldwidth=rows[j]
        left=x if align=='left' else borders[0]
        space=borders[2]-left
        last=j==len(rows)-1
        if space<3.5*size:return
        justified=not last or (block.get('chain') and block['id']!=block['chain'][-1])
        cap=.135 if strong else .16 if justified else .028 if block['role']=='body' else .045
        points=[old]if last else range(max(1,old-6),min(len(text),old+7))
        nxt={}
        for stop in points:
            if stop!=old and (stop in atoms or stop in groups or stop in marks or text[stop-1].isspace()
                    or text[stop] in FORBID_START or text[stop-1]in FORBID_END):continue
            for start,(count,score,lines,deltas)in states.items():
                if stop<=start:continue
                word=text[start:stop].strip()
                if not word:continue
                changed=word!=string
                cost=score;squeeze=[]
                if changed:
                    if (word[0] in FORBID_START or word[-1] in FORBID_END or short_ending(word)
                        or (last and len(word)<min(3,len(string)))):continue
                    asc,desc=ink(face,word)
                    a,d=ink(face,string)
                    if (asc>a+.001 or desc>d+.001):
                        if y-size*asc<borders[1] or y+size*desc>borders[3]:continue
                        if lines and y-size*asc<lines[-1][2]+ink(face,lines[-1][0])[1]*size+.022*size:continue
                        if not last and y+size*desc>rows[j+1][2]-ink(face,rows[j+1][0])[0]*size-.022*size:continue
                    width=measure(face,word)*size
                    if width>space+.001:
                        squeeze=tighten(word,(width-space)/size)
                        if not squeeze:continue
                        cost+=.12+.66*(width-space)/size
                        width-=size*sum(m for _,m in squeeze)/1000
                    step=0. if squeeze else min(cap*size,max(0,space-width)/max(1,len(word)-1))
                    length=width+step*(len(word)-1)
                    indent=(space-length)*({'center':.5,'right':1}.get(align,0))
                    line=[word,round(left+indent,3),y,size,face,round(step,4),round(length,3)]
                    if strong:
                        cost+=.23*abs(length/size-mean)
                        if word[0] in '的了着过与':cost+=.90
                        if word[-1] in '携为于被把向在将由与从':cost+=.6
                    elif not last:
                        rag=(space-length)/size
                        if rag>max(1.85 if space/size<7 else 1.55,(space-oldwidth)/size+.4):continue
                        cost+=.6*rag+.9*rag**2
                        cost+=max(0,step/size-.11)*2
                    elif len(word)<len(string):
                        cost+=max(0,min(5,len(string))-len(word))*.8
                    cost+=.12+.055*abs(stop-old)
                    if stop!=old and not last:
                        if text[stop-2:stop].startswith('·') or text[stop:stop+2].endswith('·'):cost+=1.22 if strong else .34
                        if text[stop-1] in "。！？，；":cost-=.21
                else:line=rows[j]
                key=count+int(stop in marks),cost
                if stop not in nxt or key<nxt[stop][:2]:
                    nxt[stop]=(*key,[*lines,line],{**deltas,j:squeeze} if squeeze else deltas)
        if not nxt:return
        states=nxt
    loss,_,chosen,forced=states[len(text)]
    old_count=sum(e in marks for e in ends)
    if loss>=old_count:return
    for a,b in zip(chosen,chosen[1:]):
        if a[2]+size*ink(face,a[0])[1]+size*.02>b[2]-size*ink(face,b[0])[0]:return
    return chosen,forced

def refine(block):
    block.pop('line_groups',None)
    result=improve(block)
    if not result:return {}
    chosen,forced=result
    text=block['zh'];marks=hazards(text)
    def breaks(rows):
        cuts=offsets(text,[r[0]for r in rows])
        return [[j,marks[j]]for j in cuts if j in marks]
    start=breaks(block['runs']);end=breaks(chosen)
    if not start or len(start)<=len(end):return {}
    block['line_groups']=dict(before=start,after=end,compressed=sorted(forced))
    block['runs']=chosen
    return forced
