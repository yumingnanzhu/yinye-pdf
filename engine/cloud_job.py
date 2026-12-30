"""Two explicit stages. Preparing or resuming the preview cannot allocate a notebook."""
from __future__ import annotations
import sys,time,os,subprocess,re,traceback,hashlib
from pathlib import Path
from project import ROOT,read,store,home,valid_source,output,isolate,write_status,status,done_status
import cloud_plan
from colab_link import spec
from export import build

def checked_preview(work,token,preview_id,units):
    spec.limits(units,0,units)
    data=cloud_plan.preview(work)
    if (data['token']!=token or data['preview']!=preview_id or
        not re.fullmatch('[0-9a-f]{64}',preview_id)):
        raise ValueError('待发文字发生变化，请重新预览')
    if data['pending'] and spec.install() is None:
        raise ValueError('找不到已安装的 Colab CLI，请检查本机环境')
    return data

def confirm_args(work,request):
    old=status(work)
    if (old.get('state')!='preview' or old.get('provider')!='colab'
        or request.get('confirmed') is not True or request.get('model')!=spec.MODEL):
        raise ValueError('请先查看发送清单，并确认使用 Colab')
    token=request.get('token','');preview_id=request.get('preview','')
    units=request.get('units')
    if (type(units) not in (int,float) or type(token) is not str or type(preview_id) is not str
        or not re.fullmatch('[a-f0-9]{64}',token) or not re.fullmatch('[a-f0-9]{64}',preview_id)):
        raise ValueError('计算单元或确认信息不完整，请重新预览')
    data=checked_preview(work,token,preview_id,units)
    if data['mode']!=old.get('mode'):raise ValueError('扫描选项发生变化，请重新预览')
    return [token,preview_id,str(units)]

def exchange(work,data,units,tick,stopped):
    token=data['token'];base=work/'colab'/token
    if not data['pending'] and not data['lease']:return
    cli=spec.install()
    if not cli:raise ValueError('未找到 Colab CLI，尚未发送文字')
    if stopped():raise InterruptedError()
    # No content, cookies, account identifiers or secrets are put in the process arguments.
    args=[str(cli),'-I','-B','-X','utf8','-u',str(ROOT/'engine/colab_link/bridge.py'),
          work.name,'--confirmed',token,'--preview',data['preview'],'--units',str(units)]
    meter=base/'meter.json'
    start=time.time()
    process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    last=None;info={}
    try:
        while process.poll() is None:
            if meter.exists():
                record=spec.read(meter)
                if record.get('updated',0)>=start-0.1:info=record
            waiting=stopped()
            update=(info.get('updated'),waiting)
            if update!=last:
                tick(info,waiting)
                last=update
            time.sleep(.65)
    except BaseException:
        # The child must get an opportunity to release its own assignment.
        (work/'stop').touch()
        process.wait()
        raise
    if meter.is_file():
        record=spec.read(meter)
        if record.get('updated',0)>=start-.1:info=record
    if (base/'lease.json').exists():raise RuntimeError('未能确认临时实例已释放，请检查 Colab 运行时。重试只会处理本次建立的实例。')
    if process.returncode==2 or stopped():raise InterruptedError()
    if process.returncode!=0 or info.get('error'):
        raise ValueError(info.get('error') or 'Colab CLI 未能完成任务，已保留收到的译文')
    if info.get('allocated') and not info.get('released'):raise ValueError('未确认显卡释放，请检查 Colab 运行时')

def run(work,mode,operation,approval=(),cached_only=False):
    started=time.time()
    stopped=lambda:(work/'stop').exists()
    total=read(work/'project.json')['pages']
    def write(state,phase,page,percent,**details):
        write_status(work,state,phase,page,percent,provider='colab',mode=mode,enhance=False,
                     elapsed=round(time.time()-started),operation=operation,cachedOnly=cached_only or operation=='confirm',**details)
    try:
        if stopped():raise InterruptedError()
        if operation=='prepare':
            def progress(phase,page,n):write('running',phase,page,(page-1)*24/max(n,1))
            data=cloud_plan.prepare(work,mode,progress,stopped,cached_only=cached_only)
            selection=cloud_plan.preview(work)
            if stopped():raise InterruptedError()
            write('preview','等待确认待发文字',0,24,segments=data['size'],completed=selection['completed'])
            return 0
        if operation!='confirm' or len(approval)!=3:raise ValueError('请先预览待发文字')
        token,pid,units=approval;units=float(units)
        path=valid_source(work)
        data=checked_preview(work,token,pid,units)
        if data['mode']!=mode:raise ValueError('识别方式不匹配，请重新预览')
        def tick(info,waiting):
            count=info.get('completed',data['completed'])
            progress=24+61*count/max(1,data['size'])
            write('running','正在保留译文并释放显卡' if waiting else info.get('phase','连接 Colab CLI'),0,progress,
                  segments=data['size'],completed=count,rate=info.get('rate',0),units=units,
                  estimate=info.get('estimate',0),released=info.get('released',False),allocated=info.get('allocated',False))
        tick({},False)
        exchange(work,data,units,tick,stopped)
        if stopped():raise InterruptedError()
        write('running','核对各页译文与跨栏位置',0,86)
        cloud_plan.assemble(work,token)
        meter=work/'colab'/token/'meter.json'
        summary=spec.read(meter) if meter.is_file() else {}
        cost=dict(estimate=summary.get('estimate',0) if data['pending'] else 0,
                  count=len(data['pending']),total=data['size'],released=not (work/'colab'/token/'lease.json').exists())
        settings=dict(enhance=False,provider='colab',token=token,mode=mode,model=spec.MODEL,cost=cost)
        def draw(i,n):
            write('running','核验成品' if i==n else '中文排版',i,88+10*i/n)
        stats=build(path,work,output(work),progress=draw,stop=stopped,settings=settings)
        done_status(work,stats,started)
        return 0
    except InterruptedError:
        last=status(work);write('paused','已暂停',last.get('page',0),last.get('percent',0))
        return 0
    except Exception as exc:
        last=status(work)
        error=str(exc) if type(exc) in (RuntimeError,ValueError,FileNotFoundError) else '无法完成当前步骤。可重新预览并继续，已接收的译文会保留。'
        if isinstance(exc,PermissionError):error='本机文件正在使用或无法写入，请稍后重新导出。云端结果会保留。'
        (work/'error.log').write_text(traceback.format_exc(),encoding='utf-8')
        write('error','处理未完成',last.get('page',0),last.get('percent',0),error=error[:300])
        return 1

if __name__=='__main__':
    isolate()
    sys.exit(run(home(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4:],
                 cached_only=sys.argv[3]=='prepare' and '--cached-only' in sys.argv[4:]))
