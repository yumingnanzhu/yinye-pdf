"""Loopback-only desktop UI. Only the separately confirmed Colab child can use the network."""
from __future__ import annotations
import sys,os,time,json,hashlib,threading,secrets,shutil,subprocess,webbrowser,logging,http.client,traceback
from pathlib import Path
from flask import Flask,request,send_file,jsonify,Response,abort,make_response
from werkzeug.serving import make_server
from werkzeug.exceptions import HTTPException
from project import *
from scan import MODELS,cv2,np,ROOT,CACHE,read,store,fitz
from localmt import GGUF,BIN
from typefaces import DEST,FACES
from layout import area
from export import render_page
from refine import EDITOR
from colab_link import spec
import cloud_plan,cloud_job
WEB=ROOT/'web'
app=Flask(__name__,static_folder=None)
app.config.update(MAX_CONTENT_LENGTH=2*1024**3)
token=secrets.token_urlsafe(32)
lock=threading.RLock()
jobs=threading.RLock()
current=None
suggesting=False
port=18637
server=None
marker=hashlib.sha256(str(ROOT).encode()).hexdigest()[:24]
def live():
    return current is not None and current[1].poll() is None
def busy(work):
    return live() and current[0]==work
def check_page(work,p):
    if not 1<=p<=read(work/'project.json')['pages']:abort(404)
def edition(work):
    if not output(work).is_file():raise ValueError('请先完成整份翻译')
@app.before_request
def security():
    if request.host!=f'127.0.0.1:{port}':abort(403)
    if request.path not in ('/','/ready','/style.css','/app.js','/mark.svg') and not secrets.compare_digest(request.cookies.get('yinye',''),token):abort(403)
    if request.method!='GET' and request.method!='HEAD':
        if request.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}') or not secrets.compare_digest(request.headers.get('X-Yinye',''),token):abort(403)
@app.after_request
def headers(response):
    response.headers.update({'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Cross-Origin-Resource-Policy':'same-origin','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    if response.mimetype=='application/pdf':response.headers.pop('Content-Security-Policy',None)
    return response
@app.errorhandler(Exception)
def handle(exc):
    if isinstance(exc,HTTPException):
        return jsonify(error={403:'页面会话已更新，请刷新',404:'未找到此页面',413:'文件超过 2 GB'}.get(exc.code,'请求未完成')),exc.code
    if isinstance(exc,(ValueError,FileNotFoundError,fitz.FileDataError)):
        return jsonify(error='无法读取 PDF，请确认文件未损坏' if isinstance(exc,fitz.FileDataError) else str(exc)[:300]),400
    with open(CACHE/'ui.log','a',encoding='utf8') as log:traceback.print_exc(file=log)
    return jsonify(error='操作未完成，请重试。错误记录在 data/ui.log'),500
@app.get('/ready')
def ready():return jsonify(app=marker)
@app.get('/')
def index():
    r=make_response((WEB/'index.html').read_text(encoding='utf8').replace('__TOKEN__',token))
    r.set_cookie('yinye',token,httponly=True,samesite='Strict')
    return r
@app.get('/<name>')
def assets(name):
    if name not in ('style.css','app.js','mark.svg'):abort(404)
    return send_file(WEB/name)
@app.get('/api/library')
def library():
    with jobs:
        docs=list_records()
        for d in docs:
            if d['state']=='running' and not busy(home(d['id'])):
                w=home(d['id'])
                write_status(w,'paused','上次任务中断，可继续',d['page'],d['percent'],mode=d.get('mode','small'),only_export=d.get('only_export',False),enhance=d.get('enhance',True),provider=d.get('provider','offline'),cachedOnly=d.get('cachedOnly',False))
                d.update(status(w))
        return jsonify(docs=docs,active=current[0].name if live() else None)
@app.get('/api/environment')
def environment():
    return jsonify(colab=bool(spec.install()),cloudModel=spec.MODEL,report=(ROOT/'output/核验报告.html').is_file(),
        model=GGUF.stem,modelSize=GGUF.stat().st_size if GGUF.exists() else 0,editor=EDITOR.stem,editorSize=EDITOR.stat().st_size if EDITOR.exists() else 0,engine=BIN.exists(),ocr=all((MODELS/k/'inference.pdiparams').exists() for k in ['PP-DocLayoutV3','PP-OCRv6_small_det','PP-OCRv6_small_rec']),tiny=all((MODELS/('PP-OCRv6_tiny_'+k)/'inference.pdiparams').exists() for k in ('det','rec')),fonts=all((DEST/(f+'.ttf')).exists() for f in FACES),outDir=str(OUTPUT),free=shutil.disk_usage(ROOT).free,ocrDir=str(MODELS),python=sys.executable,version=fitz.__version__)

@app.post('/api/report')
def report():
    path=ROOT/'output/核验报告.html'
    if not path.is_file() or path.resolve()!=path:abort(404)
    webbrowser.open(path.resolve().as_uri())
    return jsonify(ok=True)

@app.get('/api/<uid>/colab-preview')
def cloud_preview(uid):
    work=home(uid)
    if busy(work) or status(work).get('state')!='preview':raise ValueError('请先准备好待发送的文字')
    return jsonify(cloud_plan.preview(work))

@app.post('/api/<uid>/restore')
def restore(uid):
    work=home(uid)
    with jobs:
        if busy(work) or suggesting:raise ValueError('请先暂停当前任务')
        previous=work/'previous-status.json'
        if previous.is_file() and output(work).is_file():
            data=read(previous)
            data['updated']=time.time()
            store(work/'status.json',data)
        elif output(work).is_file() and (work/'audit.json').exists():
            data=read(work/'audit.json')
            quality=read(work/'quality.json') if (work/'quality.json').is_file() else {}
            write_status(work,'done','已完成',len(data),100,provider=quality.get('provider','offline'),mode=quality.get('mode','small'),
                         enhance=quality.get('enhance',True),characters=sum(x['characters']for x in data),
                         checks=sum(bool(x['warnings'] or x['geometry'] or x['missing_glyphs'])for x in data),
                         blocks=sum(x['translated_frames']for x in data))
        else:write_status(work,'ready','等待翻译')
        previous.unlink(missing_ok=True)
        return jsonify(summary(work))
@app.post('/api/import')
def upload():
    name=request.args.get('name','文件.pdf')
    if not name.lower().endswith('.pdf'):raise ValueError('请选择 PDF 文件')
    tmp=CACHE/(secrets.token_hex(12)+'.upload.pdf')
    try:
        with open(tmp,'xb') as target:shutil.copyfileobj(request.stream,target,length=1024**2)
        if not tmp.stat().st_size:raise ValueError('文件为空')
        with lock, jobs:
            return jsonify(summary(register(tmp,name,True)))
    finally:
        try:tmp.unlink(missing_ok=True)
        except PermissionError:
            # A malformed PDF can still be referenced by the error handler for this request.
            def discard():
                import gc
                for _ in range(5):
                    time.sleep(1);gc.collect()
                    try:tmp.unlink(missing_ok=True);break
                    except PermissionError:continue
            threading.Thread(target=discard,daemon=True).start()
@app.post('/api/<uid>/run')
def start(uid):
    global current
    work=home(uid);params=request.get_json() or {}
    with jobs:
        if live() or suggesting:raise ValueError('本机正在翻译其他内容，完成或暂停后再开始')
        previous=status(work)
        action=params.get('action','start')
        if action not in ('start','resume','export','prepare-colab','confirm-colab'):abort(400)
        cloud=action in ('prepare-colab','confirm-colab') or (
            action=='resume' and not previous.get('only_export') and previous.get('provider')=='colab')
        if action=='resume':
            mode=previous.get('mode','small');only=previous.get('only_export',False)
        else:
            only=action=='export'
            mode=previous.get('mode','small') if only else params.get('mode','small')
        if action=='confirm-colab':mode=previous.get('mode','small')
        if mode not in ('small','tiny'):abort(400)
        approved=cloud_job.confirm_args(work,params) if action=='confirm-colab' else []
        locked=cloud and not approved and (params.get('cachedOnly') is True or
            action=='resume' and previous.get('cachedOnly') is True)
        enhance=previous.get('enhance',True) if only or action=='resume' else bool(params.get('enhance',True))
        if only:edition(work)
        if not only and previous.get('state')=='done' and output(work).is_file():store(work/'previous-status.json',previous)
        (work/'stop').unlink(missing_ok=True)
        write_status(work,'running','正在启动',0,0,mode=mode,only_export=only,enhance=False if cloud else enhance,
                     provider='colab' if cloud else previous.get('provider','offline') if only else 'offline',cachedOnly=bool(locked))
        if cloud:
            args=[sys.executable,'-B','-X','utf8','-u',str(ROOT/'engine/cloud_job.py'),uid,mode,'confirm' if approved else 'prepare',*approved]
            if locked:args.append('--cached-only')
        else:
            args=[sys.executable,'-B','-X','utf8','-u',str(ROOT/'engine/worker.py'),uid,mode]+(['--export'] if only else [])+([] if enhance else ['--draft-only'])
        try:
            with open(work/'task.log','wb') as log:
                proc=subprocess.Popen(args,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except Exception:
            store(work/'status.json',previous)
            raise
        current=(work,proc)
        return jsonify(summary(work))
@app.post('/api/<uid>/pause')
def pause(uid):
    work=home(uid)
    if busy(work):(work/'stop').touch()
    return jsonify(ok=True)
@app.get('/api/<uid>/pdf')
def pdf(uid):
    work=home(uid);edition(work)
    return send_file(output(work),as_attachment=request.args.get('download')=='1',mimetype='application/pdf',conditional=True)
def comparison_file(work,kind):
    available=comparisons(work).get(kind)
    if not available or request.args.get('version')!=available[1][:16]:abort(404)
    return available[0]
@app.get('/api/<uid>/compare/<kind>')
def compare_file(uid,kind):
    return send_file(comparison_file(home(uid),kind),mimetype='application/pdf',conditional=True)
@app.post('/api/<uid>/folder')
def folder(uid):
    work=home(uid);edition(work)
    if os.name=='nt':
        os.startfile(str(OUTPUT))
    else:
        tool='open' if sys.platform=='darwin' else 'xdg-open'
        if not shutil.which(tool):raise ValueError('请手动打开输出目录 '+str(OUTPUT))
        subprocess.Popen([tool,str(OUTPUT)],stdin=subprocess.DEVNULL)
    return jsonify(ok=True)
@app.get('/api/<uid>/audit')
def audit(uid):
    work=home(uid)
    return jsonify(read(work/'audit.json') if (work/'audit.json').exists() else [])
@app.post('/api/<uid>/find')
def find_text(uid):
    from book_search import find
    work=home(uid);edition(work)
    if busy(work):raise ValueError('正在更新该文档，请在完成后查找')
    if request.content_length and request.content_length>4096:raise ValueError('查找内容过长')
    with lock:return jsonify(find(work,request.get_json()))
def draft(work,p):
    return (work/'edits'/f'{p:03}.json').exists() and (work/'unsaved').exists()
def load_draft(work,p):
    original_doc=fitz.open(original(work));tmp=fitz.open()
    try:fr,_=render_page(tmp,original_doc[p-1],work,p)
    finally:original_doc.close()
    return tmp,fr
@app.get('/api/<uid>/page/<int:p>')
def preview(uid,p):
    work=home(uid);check_page(work,p)
    kind=request.args.get('kind','source')
    width=max(84,min(3400,request.args.get('width',880,type=int)))
    with lock:
        if kind=='source':doc=fitz.open(original(work));page=doc[p-1]
        elif kind in ('automatic','generic'):
            doc=fitz.open(comparison_file(work,kind));page=doc[p-1]
        elif kind=='zh':
            edition(work)
            if draft(work,p) and width>260:
                doc,_=load_draft(work,p);page=doc[0]
            else:doc=fitz.open(output(work));page=doc[p-1]
        else:abort(400)
        try:
            scale=min(width/page.rect.width,5900/page.rect.height)
            pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB)
            data=pix.tobytes('jpeg',jpg_quality=91 if width>260 else 79)
        finally:doc.close()
        r=Response(data,mimetype='image/jpeg');r.headers['Cache-Control']='private,max-age=600'
        return r
@app.get('/api/<uid>/blocks/<int:p>')
def blocks(uid,p):
    work=home(uid);edition(work);check_page(work,p)
    with lock:
        if draft(work,p):
            doc,fr=load_draft(work,p);doc.close()
        else:fr=read(work/'print'/f'{p:03}.json')
    visible=[]
    for b in fr['blocks']:
        item={k:b[k] for k in ('id','role','src','zh','b','flags','retain','scale','align','reviewed','manual','face','transcript','variants') if k in b}
        if b.get('extended'):item['b']=[b['b'][0],b['b'][1],b['frame'][2],b['b'][3]]
        visible.append(item)
    return jsonify(size=fr['size'],note=fr.get('note',''),blocks=visible)
@app.post('/api/<uid>/blocks/<int:p>')
def edit(uid,p):
    work=home(uid);edition(work);check_page(work,p)
    if busy(work):raise ValueError('处理期间不能编辑')
    patch=request.get_json()
    path=work/'edits'/f'{p:03}.json'
    with lock:
        edits=read(path) if path.is_file() else {}
        base=read(work/'print'/f'{p:03}.json')
        idx=int(patch.get('id',0))
        if patch.get('action')=='reset':
            edits.pop(str(idx),None)
        else:
            text=patch.get('zh','').strip()
            if len(text)>6000 or not text and not patch.get('retain'):raise ValueError('请输入 1 到 6000 字的译文')
            if patch.get('align') not in ('center','left','right'):raise ValueError('对齐方式无效')
            value={'zh':text,'scale':max(.7,min(1.35,float(patch.get('scale',1)))),'align':patch['align'],'retain':bool(patch.get('retain'))}
            if patch.get('face') in FACES:value['face']=patch['face']
            if isinstance(patch.get('transcript'),str) and patch['transcript'].strip():
                value['transcript']=patch['transcript'].strip()[:3200]
            if idx==0:
                coords=list(map(int,patch['b']));w,h=base['size']
                if len(coords)!=4 or not(0<=coords[0]<coords[2]<=w and 0<=coords[1]<coords[3]<=h) or area(coords)<100:raise ValueError('补排区域太小或超出页面')
                idx=max([9999]+list(map(int,edits)))+1
                value.update(manual=True,b=coords,src=value.get('transcript','手动补排'),overprint=True)
            elif str(idx) in edits and edits[str(idx)].get('manual'):
                value={**edits[str(idx)],**value}
            else:
                b=next((b for b in base['blocks'] if b['id']==idx),None)
                if not b:abort(404)
                value.update(original=b['src'])
            edits[str(idx)]=value
        store(path,edits)
        (work/'unsaved').touch()
        return jsonify(ok=True,id=idx)
@app.post('/api/<uid>/suggest/<int:p>')
def suggest(uid,p):
    global suggesting
    work=home(uid);edition(work);check_page(work,p)
    request_data=request.get_json()or{}
    block=int(request_data.get('block',0))
    source=str(request_data.get('source','')).strip()
    if len(source)>3200:raise ValueError('选区文字请控制在 3200 个字符以内')
    coords=request_data.get('b')or[]
    scan=bool(request_data.get('scan'))
    if scan:
        coords=list(map(int,coords))
        w,h=read(work/'print'/f'{p:03}.json')['size']
        if len(coords)!=4 or not(0<=coords[0]<coords[2]<=w and 0<=coords[1]<coords[3]<=h) or area(coords)<100:raise ValueError('选区太小或超出页面')
    elif not source:raise ValueError('请填写英文原文或使用选区识别')
    with jobs:
        if live() or suggesting:raise ValueError('本机正在处理其他翻译，请稍后再试。')
        suggesting=True
    try:
        args=[sys.executable,'-B','-X','utf8','-u',str(ROOT/'engine/suggest.py')]
        data=json.dumps(dict(id=uid,page=p,source=source,scan=scan,b=coords,block=block),ensure_ascii=False)
        result=subprocess.run(args,cwd=ROOT,capture_output=True,input=data,encoding='utf8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for line in reversed(result.stdout.splitlines()):
            if line.startswith('YINYE_RESULT '):return jsonify(json.loads(line[13:]))
        raise ValueError('局部翻译没有完成。请在本机环境中检查识别与翻译模型。')
    finally:
        with jobs:suggesting=False
@app.post('/api/quit')
def quit_ui():
    if live() or suggesting:raise ValueError('请先暂停正在进行的翻译，或等待选区翻译结束。')
    threading.Thread(target=server.shutdown,daemon=True).start()
    return jsonify(ok=True)
def launch():
    global port,server
    isolate();CACHE.mkdir(exist_ok=True);OUTPUT.mkdir(parents=True,exist_ok=True)
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    headless='--headless' in sys.argv
    if '--port' in sys.argv:port=int(sys.argv[sys.argv.index('--port')+1])
    for n in range(port,port+15):
        port=n;url=f'http://127.0.0.1:{port}/'
        try:
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=.18)
            c.request('GET','/ready');resp=c.getresponse();data=resp.read(400);c.close()
            if marker.encode() in data:
                print(url,flush=True)
                if not headless:webbrowser.open(url)
                return
        except (OSError,http.client.HTTPException):pass
        try:server=make_server('127.0.0.1',port,app,threaded=True);break
        except (SystemExit,OSError):continue
    if server is None:raise OSError('没有空闲的本机端口')
    print(url,flush=True)
    if not headless:webbrowser.open(url)
    server.serve_forever()
if __name__=='__main__':
    try:launch()
    except KeyboardInterrupt:pass
    except BaseException:
        CACHE.mkdir(exist_ok=True)
        (CACHE/'startup.log').write_text(traceback.format_exc(),encoding='utf8')
        if os.name=='nt' and '--headless' not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,'启动未完成，请查看项目 data 文件夹中的 startup.log。','印页',16)
        raise
