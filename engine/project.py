"""Local library. Only original PDFs, verified editions, and small resumable records are retained."""
from __future__ import annotations
from pathlib import Path
from functools import lru_cache
import time, os, re, sys, socket, json, secrets, hashlib
from scan import ROOT, CACHE, fitz, digest, store, read
OUTPUT=ROOT/'output'/'pdf'
def isolate():
    """Reject accidental external connections from Python code, including model auto-downloads."""
    def guard(event,args):
        if event=='socket.connect':
            address=args[1]
            if not isinstance(address,tuple) or address[0] not in ('127.0.0.1','::1'):
                raise PermissionError('离线模式禁止连接外网')
        if event=='socket.getaddrinfo' and args[0] not in ('localhost','127.0.0.1','::1',None):
            raise PermissionError('离线模式禁止外部域名查询')
    sys.addaudithook(guard)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',NO_PROXY='localhost,127.0.0.1,::1',PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True')
def home(uid):
    if not re.fullmatch('[0-9a-f]{16}',uid):raise ValueError('无效记录编号')
    path=CACHE/uid
    if not (path/'project.json').is_file():raise FileNotFoundError('未找到文档记录')
    return path
def original(work):
    p=(ROOT/read(work/'project.json')['source']).resolve()
    if not p.is_relative_to(ROOT) or p.suffix.lower()!='.pdf':raise ValueError('无效原件')
    return p
def output(work):
    name=read(work/'project.json')['out']
    if Path(name).name!=name or not name.endswith('.pdf'):raise ValueError('无效文件名')
    return OUTPUT/name
def status(work):
    return read(work/'status.json') if (work/'status.json').is_file() else {'state':'ready','phase':'等待翻译','page':0,'percent':0}
def write_status(work,state,phase,page=0,percent=0,**extra):
    store(work/'status.json',dict(state=state,phase=phase,page=page,percent=round(percent,2),updated=time.time(),**extra))
def register(path,name=None,incoming=False):
    p=Path(path).resolve()
    if not p.is_relative_to(ROOT):raise ValueError('请通过文件选择器导入 PDF')
    name=Path(name or p.name).name
    if not name.lower().endswith('.pdf'):raise ValueError('只支持 PDF 文件')
    with p.open('rb') as handle:
        if b'%PDF-' not in handle.read(1024):raise ValueError('无法读取 PDF，文件格式错误或内容已损坏')
    try:document=fitz.open(p,filetype='pdf')
    except fitz.FileDataError:document=None
    if document is None:
        # Release the failing parser's stream before Windows removes the staging file.
        import gc
        gc.collect()
        raise ValueError('无法读取 PDF，请确认文件完整')
    with document as d:
        if not d.is_pdf:raise ValueError('文件格式不是 PDF')
        if d.needs_pass:raise ValueError('这是加密文件，请先移除打开密码后再导入')
        if not len(d):raise ValueError('文件没有可用页面')
        n=len(d)
        d[0].rect
    sha=digest(p);work=CACHE/sha[:16];work.mkdir(exist_ok=True,parents=True)
    if (work/'project.json').exists():
        info=read(work/'project.json')
        if info['sha']!=sha:raise ValueError('文件标识冲突')
        if original(work).is_file() and digest(original(work))==sha:return work
    if incoming:
        found=next((x for x in ROOT.glob('*.pdf') if x.stat().st_size==p.stat().st_size and digest(x)==sha),None)
        if found:p=found
        else:
            target=work/'original.pdf'
            p.replace(target);p=target
    stem=re.sub(r'[\x00-\x1f<>:"/\\|?*]','_',Path(name).stem).strip('. ')[:95] or '文档'
    out=stem+' · 中文版.pdf'
    conflicts={read(x)['out'] for x in CACHE.glob('*/project.json') if x.parent!=work}
    if out.casefold() in {v.casefold() for v in conflicts} or (OUTPUT/out).exists() and not (work/'project.json').exists():
        out=stem+' · 中文版 '+sha[:6]+'.pdf'
    store(work/'project.json',{'id':work.name,'name':name,'source':str(p.relative_to(ROOT)),'out':out,'pages':n,'size':p.stat().st_size,'sha':sha,'created':time.time()})
    return work
@lru_cache(maxsize=8192)
def _frame_mode(path,mtime,size):
    # Cache only a mode string, never the newspaper itself.
    return read(path).get('mode','small')
def cached_mode(work,pages):
    """A UI hint only. The worker checks every page again in cache-only mode."""
    try:
        result=None
        for n in range(1,pages+1):
            path=work/'frames'/f'{n:03}.json'
            st=path.stat()
            mode=_frame_mode(path,st.st_mtime_ns,st.st_size)
            if mode not in ('small','tiny') or result and mode!=result:return None
            result=mode
        return result
    except (OSError,ValueError,AttributeError):return None
@lru_cache(maxsize=12)
def _printed_digest(path,size,mtime,changed):
    return digest(path)

def comparisons(work,info=None):
    """Read-only parallel editions, registered after a verified test export.

    Never use uploaded names or request parameters as paths. Do not let a
    missing, stale or invalid comparison block the normal library.
    """
    entry=work/'comparisons.json'
    if not entry.is_file():return {}
    try:
        book=info or read(work/'project.json')
        rec=read(entry)
        if rec['source']!=book['sha'] or rec['pages']!=book['pages']:return {}
        folder=ROOT/'output'/'模型对照'
        if folder.resolve()!=folder:return {}
        items={}
        for kind in ('automatic','generic'):
            row=rec.get(kind)
            if not isinstance(row,dict):continue
            name=row.get('name')
            if not isinstance(name,str) or not re.fullmatch(r'[^:<>"/\\|?*\x00-\x1f]+\.pdf',name):continue
            path=folder/name
            try:
                if path.resolve()!=path or not path.is_file():continue
                st=path.stat()
                value=_printed_digest(path,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
                if value==row.get('sha'):items[kind]=(path,value)
            except OSError:continue
        return items
    except (KeyError,TypeError,ValueError,AttributeError,OSError):return {}

def summary(work):
    info=read(work/'project.json');out=output(work)
    data={k:info[k] for k in ('id','name','pages','size','created','out')}
    data.update(status(work))
    data['comparisons']={k:v[:16] for k,(_,v)in comparisons(work,info).items()}
    data['cachedMode']=cached_mode(work,info['pages']) if data.get('state')!='running' else None
    quality=read(work/'quality.json') if (work/'quality.json').exists() else {}
    data['editionProvider']=quality.get('provider','offline')
    data.setdefault('provider',data['editionProvider'] if data['state']=='done' or data.get('only_export') else 'offline')
    data['canRestore']=out.is_file() and (work/'audit.json').is_file()
    if info.get('previous'):data['previous']=info['previous']
    data.update(available=out.exists(),original=original(work).is_file(),modified=(work/'unsaved').exists(),edition=out.stat().st_mtime_ns//1000000 if out.exists() else 0)
    return data
def list_records():
    result=[]
    for project in CACHE.glob('*/project.json'):
        try:result.append(summary(project.parent))
        except (ValueError,OSError):continue
    return sorted(result,key=lambda item:item.get('updated',item['created']),reverse=True)
def valid_source(work):
    path=original(work)
    if not path.is_file():raise FileNotFoundError('找不到原件。重新导入相同 PDF 即可继续。')
    if digest(path)!=read(work/'project.json')['sha']:raise ValueError('原件已改变。请作为新文件重新导入，缓存不会被混用。')
    return path
def done_status(work,stats,started):
    quality=read(work/'quality.json') if (work/'quality.json').exists() else {}
    mode=quality.get('mode',status(work).get('mode','small'))
    write_status(work,'done','已完成',len(stats),100,elapsed=round(time.time()-started,1),characters=sum(x['characters'] for x in stats),
                 checks=sum(bool(x['warnings'] or x['geometry'] or x['missing_glyphs']) for x in stats),
                 blocks=sum(x['translated_frames'] for x in stats),mode=mode,enhance=quality.get('enhance',status(work).get('enhance',True)),
                 provider=quality.get('provider','offline'),cost=quality.get('cost'))
    (work/'unsaved').unlink(missing_ok=True)
    (work/'previous-status.json').unlink(missing_ok=True)
def log_error(work,err):
    import traceback
    (work/'error.log').write_text(traceback.format_exc(),encoding='utf8')
    msg=str(err)
    if isinstance(err,PermissionError) and '.pdf' in msg:msg='请关闭正在占用的输出文件，然后继续，已翻译的内容会保留。'
    if 'not a pdf' in msg.lower():msg='无法打开这个 PDF，请确认文件完整。'
    old=status(work);write_status(work,'error','处理未完成',old.get('page',0),old.get('percent',0),error=msg[:350],mode=old.get('mode','small'),only_export=old.get('only_export',False),enhance=old.get('enhance',True))
if __name__=='__main__':
    for path in ROOT.glob('*.pdf'):print(summary(register(path)))
