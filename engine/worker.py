"""One process per document, cooperative pause at OCR/page/segment boundaries."""
from __future__ import annotations
import sys,time,traceback,os,gc
from pathlib import Path
from project import *
from scan import fitz,store,read,ROOT,CACHE,pixels
import translate as mt
from input_pdf import Reader
from localmt import Model
from export import build
import refine,continuation
def run(work,mode='small',only_export=False,enhance=True):
    mt.use_glossary(work)
    started=time.time();info=read(work/'project.json')
    total=info['pages']
    stopped=lambda:(work/'stop').exists()
    def tick(phase,page,percent,**values):
        write_status(work,'running',phase,page,percent,elapsed=round(time.time()-started),mode=mode,only_export=only_export,enhance=enhance,**values)
        if stopped():raise InterruptedError()
    try:
        tick('检查文件',0,.1)
        path=valid_source(work)
        if not only_export:
            if enhance and not refine.EDITOR.is_file():raise FileNotFoundError('未找到二次校译模型 '+str(refine.EDITOR))
            stop_at=64 if enhance else 88
            model=None
            reader=Reader(work,mode)
            db=mt.Translations(work)
            try:
                with fitz.open(path) as doc:
                    for page in range(1,total+1):
                        key=f'{page:03}.json'
                        target=work/'zh'/key
                        base=(page-1)/total*stop_at
                        if target.exists():
                            existing=read(target)
                            if existing.get('mode','small')==mode and existing.get('version')==mt.VERSION:
                                tick('已读取上次完成的页面',page,base+stop_at/total);continue
                        def sub(phase):
                            fraction={'分析版面':.02,'识别文字':.1,'重建分栏':.36,'复查漏行':.39}[phase]
                            tick(phase,page,base+fraction*stop_at/total)
                        tick('读取原页',page,base)
                        frame=reader.page(doc[page-1],page,sub,stopped)
                        frame['version']=mt.VERSION
                        if frame['blocks'] and model is None:
                            tick('加载本地翻译模型',page,base+.41*stop_at/total)
                            model=Model().start()
                        def update(i,n):
                            tick('翻译段落',page,base+(.42+.58*i/max(n,1))*stop_at/total,completed=i,segments=n)
                        db.page(page,frame,model,update,stopped)
                        print(f'{page}/{total} translated {len(frame["blocks"])}',flush=True)
                        if page%3==0:fitz.TOOLS.store_shrink(60)
                if total>1:
                    def together(src):
                        nonlocal model
                        if t:=db.lookup(src,'body'):return t
                        if model is None:model=Model().start()
                        t=mt.translate_text(model,src,'body')
                        db.save(src,'body',t)
                        return t
                    def progress(page,i,n):
                        tick('核对跨页续文',page,stop_at,completed=i,segments=n)
                    continuation.rebuild(work,total,together,stopped,progress)
            finally:
                if model:model.close()
                db.close()
                del reader;gc.collect()
            if enhance:
                def check_terms(i,n):tick('核对文中译名',1,64+i/max(1,n),completed=i,segments=n)
                def feedback(page,index,n,i,m):
                    tick('本机校译',page,65+23*(index+(i/max(1,m) if m else 1))/n,completed=i,segments=m)
                refine.run(work,range(1,total+1),feedback,stopped,on_terms=check_terms)
        begin=0 if only_export else 88
        tick('准备排版',1,begin)
        def draw(i,n):tick('核验成品' if i==n else '中文排版',i,begin+(98-begin)*i/n)
        settings=None if only_export else dict(enhance=enhance,provider='offline',mode=mode)
        stats=build(path,work,output(work),progress=draw,stop=stopped,settings=settings)
        done_status(work,stats,started)
        print('verified',len(stats),flush=True)
    except InterruptedError:
        old=status(work);write_status(work,'paused','已暂停',old.get('page',0),old.get('percent',0),mode=mode,only_export=only_export,enhance=enhance)
    except Exception as e:
        log_error(work,e)
        traceback.print_exc()
        return 1
    return 0
if __name__=='__main__':
    isolate()
    work=home(sys.argv[1])
    sys.exit(run(work,sys.argv[2],'--export' in sys.argv,'--draft-only' not in sys.argv))
