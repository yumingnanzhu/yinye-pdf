"""Translate a selected rectangle or a corrected transcript without ever saving to the edition."""
import json,sys,gc,re
from pathlib import Path
from project import isolate,home,valid_source,status
from scan import ROOT,fitz,cv2,pixels,lines,ocr_engine,read
from layout import join_text,clean,overlap,height
from translate import translate_text,context_for,use_glossary
from localmt import Model
from refine import EDITOR,revise,issues
def recognize(work,page,coords):
    with fitz.open(valid_source(work))as doc:
        img=pixels(doc[page-1])
    x,y,X,Y=coords
    piece=img[y:Y,x:X].copy()
    if not piece.size:raise ValueError('选区为空，请重新框选。')
    factor=min(3.,max(1.,1250/max(piece.shape[:2])))
    if factor>1.05:piece=cv2.resize(piece,None,fx=factor,fy=factor,interpolation=cv2.INTER_CUBIC)
    if cv2.cvtColor(piece,cv2.COLOR_BGR2GRAY).mean()<120:piece=255-piece
    piece=cv2.copyMakeBorder(piece,23,23,23,23,cv2.BORDER_CONSTANT,value=(255,255,255))
    blocks=lines(ocr_engine('small'),piece)
    if not blocks:raise ValueError('没有识别到文字。请包含完整的一行或一段，也可以直接输入英文。')
    blocks.sort(key=lambda row:(row[1][1],row[1][0]))
    return join_text([row[0]for row in blocks])
def infer_block(frame,box,src):
    # If the user traces an existing headline, recover its neighbours as well as its role.
    matches=[(overlap(q['b'],box)+overlap(box,q['b']),q['id'],q) for q in frame['blocks']
             if not q.get('manual') and overlap(q['b'],box)>.65 and overlap(box,q['b'])>.26]
    if matches:return max(matches)[2]
    words=re.findall(r'\b[A-Za-z]+\b',src)
    title=(3<=len(words)<=18 and not src.endswith(('.',',',';')) and
           sum(k[0].isupper() for k in words)>=.55*len(words) and height(box)>=1.23*frame['base'])
    return dict(src=src,role='title' if title else 'body',b=box,em=frame['base'])
def main(req):
    work=home(req['id']);page=req['page'];src=clean(req['source']);context=''
    use_glossary(work)
    frame=read(work/'print'/f'{page:03}.json')
    b=next((b for b in frame['blocks'] if b['id']==req.get('block')),None)
    if req['scan']:
        src=recognize(work,page,req['b'])
        gc.collect()
    if not src or len(src)>3200:raise ValueError('请一次选择不超过 3200 字符的一段文字。')
    if (not b or b.get('manual')) and req.get('b'):b=infer_block(frame,req['b'],src)
    role=b['role'] if b else 'body'
    if role in ('title','sub') and len(src)<175:
        w,h=frame['size']
        context='版面为'+('横版' if w>h else '竖版')+'。'+context_for(frame['blocks'],b)
    improved=status(work).get('enhance',True) and EDITOR.is_file()
    if improved and len(src)<=950:
        # A fresh translation, independent from the existing draft.
        task=dict(src=src,draft='',role=role,context=context,flags=[])
        with Model(weights=EDITOR)as model:
            zh=revise(model,task)
        problems=issues(src,zh,role)
        if not zh or {'额外说明','无中文','疑似重复','译文偏短','标题可能增译','数字待核','时间跨度待核','否定待核','残留外文','指代待核'}&set(problems):
            with Model()as model:other=translate_text(model,src,role,context)
            if not zh or len(issues(src,other,role))<len(problems):zh=other
    else:
        with Model()as model:zh=translate_text(model,src,role,context)
    return {'source':src,'zh':zh,'flags':issues(src,zh,role)}
if __name__=='__main__':
    isolate()
    try:result=main(json.load(sys.stdin))
    except (FileNotFoundError,ValueError,RuntimeError) as e:result={'error':str(e)[:260]}
    print('YINYE_RESULT '+json.dumps(result,ensure_ascii=False),flush=True)
