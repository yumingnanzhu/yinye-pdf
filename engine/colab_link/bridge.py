"""Opt-in network helper. This process runs in the existing google-colab-cli environment.
Only the request selected by a content digest may leave the project. No implicit sign-in.
"""
from __future__ import annotations
import argparse, base64, contextlib, hashlib, io, json, logging, math, os, re, sys
import tempfile, threading, time, uuid, webbrowser
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import spec
ROOT=HERE.parents[1]

def forbid(*a,**kw):raise ValueError('请先在 Colab CLI 中登录，本次没有打开浏览器或请求新的登录')
os.environ.update(COLAB_CLI_REQUEST_TIMEOUT='35',COLAB_CLI_ASSIGN_RETRIES='0',NO_COLOR='1')
webbrowser.open=webbrowser.open_new=webbrowser.open_new_tab=forbid
logging.disable(logging.CRITICAL)

def connect():
    global Accelerator,Variant,Shape,Assignment,SessionState,ColabRuntime,ContentsClient
    from colab_cli import auth
    auth._run_remote_flow=forbid
    from colab_cli.client import Accelerator,Variant,Shape,Assignment
    from colab_cli.state import SessionState
    from colab_cli.runtime import ColabRuntime
    from colab_cli.contents import ContentsClient
    from colab_cli.common import state
    return state.client

def meter(client):
    u=client.get_consumption_user_info()
    balance,rate,count=float(u.paid_compute_units_balance),float(u.consumption_rate_hourly),int(u.assignments_count)
    if not (math.isfinite(balance) and math.isfinite(rate) and balance>=0 and rate>=0 and count>=0):
        raise RuntimeError('Colab 没有返回有效的用量记录')
    return balance,rate,count

def stage_label(x):
    return {'starting':'检查云端显卡','download':'云端下载翻译模型','checksum':'云端核对模型文件',
            'loading':'云端加载模型','translating':'Colab 正在翻译','finished':'云端已返回译文',
            'limit':'本轮预算已到','error':'云端模型未能完成'}.get(x,'等待云端准备')

def identifiers(uid,token):
    if not re.fullmatch('[a-f0-9]{16}',uid) or not re.fullmatch('[a-f0-9]{64}',token):
        raise ValueError('无效的文档或请求编号')
    base=ROOT/'data'/uid/'colab'/token
    if base.resolve()!=base or not base.is_dir():raise ValueError('本地翻译清单路径无效')
    return base

def launch_code(folder,script,content,seconds):
    if not re.fullmatch('/content/yinye_[a-f0-9]{16}',folder):raise ValueError('工作目录不正确')
    compile(script,'cloud_runtime','exec')
    code=("import pathlib, subprocess, hashlib, sys, os\n"
        "folder=pathlib.Path("+repr(folder)+")\n"
        "folder.mkdir(exist_ok=False)\n"
        "p=folder/'translate.py'\n"
        "p.write_bytes("+repr(script)+")\n"
        "if hashlib.sha256(p.read_bytes()).hexdigest()!='"+hashlib.sha256(script).hexdigest()+"':raise ValueError('source mismatch')\n"
        "pathlib.Path(str(folder)+'.txt').replace(folder/'input.txt')\n"
        "print('yinye-ready',flush=True)\n"
        "with (folder/'console.txt').open('w',encoding='utf8') as log:\n"
        "    with subprocess.Popen([sys.executable,'-u',str(p),str(folder),'"+hashlib.sha256(content).hexdigest()+"','"+str(int(seconds))+"'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace') as proc:\n"
        "        for line in proc.stdout:\n"
        "            if line.startswith('running '):print('yinye-step',flush=True)\n"
        "            else:log.write(line)\n"
        "    print('yinye-end',proc.returncode,flush=True)\n")
    compile(code,'launch','exec')
    return code

def parse_rows(raw,allowed):
    data=[]
    for s in raw.splitlines():
        if not s:continue
        try:r=json.loads(s)
        except json.JSONDecodeError:break
        if not (isinstance(r,list) and len(r)==2 and type(r[0]) is int and r[0] in allowed and spec.safe_text(r[1],3600)):
            raise ValueError('云端返回的编号或译文无效')
        data.append(r)
    return data

def merge(raw,permitted,results):
    for i,t in parse_rows(raw,permitted):
        if i in results and results[i]!=t:raise ValueError('云端同一段落出现不同译文，已保留原记录')
        results[i]=t

def session_for(a):
    return SessionState(name='yinye',token=a.runtime_proxy_info.token,url=a.runtime_proxy_info.url,endpoint=a.endpoint)

def text_file(fs,remote):
    item=fs._request('GET',remote,params={'content':'1'})
    s=item.get('content','')
    if item.get('format')=='base64':s=base64.b64decode(s).decode('utf8')
    if type(s) is not str:raise ValueError('云端文件格式不正确')
    return s

def owned_hash(endpoint):
    return hashlib.sha256(endpoint.encode()).hexdigest()

class Job:
    # The CLI entry point always binds the production model and prompt.
    # Compile-time test subclasses can supply another pinned protocol.
    protocol=spec
    def __init__(self,uid,token,units,reserve,preview_token=None,parallel_t4=False):
        self.base=identifiers(uid,token);self.token=token
        self.lease=self.base/'lease.json';self.book=self.base.parents[1]
        self.units=units;self.reserve=reserve
        self.parallel_t4=parallel_t4;self.baseline=set()
        self.status=self.base/'meter.json';self.sent=self.base/'results.json'
        self.rows=self.protocol.verified(self.base/'rows.json',token)
        self.answers=spec.results(self.sent,token,len(self.rows))
        self.pending=[r for r in self.rows if r['id'] not in self.answers]
        self.preview_id=hashlib.sha256(spec.encoded(self.pending)).hexdigest()
        if preview_token and preview_token!=self.preview_id:raise ValueError('待发送段落有变动，请重新预览')
        self.started=time.monotonic();self.stopping=threading.Event();self.lock=threading.RLock()
        self.sendlock=threading.Lock()
        self.report=dict(total=len(self.rows),completed=len(self.answers),units=units,active=False,allocated=False,rate=0)
        self.client=None;self.endpoint=None;self.reason='';self.finish_at=0
        self.last_updated=0
    def update(self,phase=None,**extra):
        with self.sendlock:
            self.report.update(extra)
            if phase:self.report['phase']=phase
            self.report.update(elapsed=int(time.monotonic()-self.started),updated=time.time(),completed=len(self.answers))
            if self.report.get('rate') and self.report.get('allocated'):
                self.report['estimate']=round((time.monotonic()-self.allocated_at)*self.report['rate']/3600,4)
            spec.atomic(self.status,self.report)
    def stop_requested(self):
        return (self.book/'stop').exists() or (self.base/'stop').exists()
    def allocated(self,client):
        return next((a for a in client.list_assignments() if a.endpoint==self.endpoint),None)
    def release(self):
        with self.lock:
            if self.endpoint is None:return True
            for attempt in range(6):
                try:
                    # Never touch an endpoint discovered by user name or list position.
                    if self.allocated(self.client) is None:
                        self.endpoint=None
                        self.lease.unlink(missing_ok=True)
                        self.update(active=False,rate=0,released=True)
                        return True
                except Exception:pass
                try:self.client.unassign(self.endpoint)
                except Exception:pass
                time.sleep(2+attempt)
            self.update('未确认显卡已释放，请检查 Colab 运行时',released=False)
            return False
    def guard(self):
        bad=0;next_meter=time.monotonic()+12
        while not self.stopping.wait(2):
            now=time.monotonic()
            if self.stop_requested():self.reason='已暂停'
            elif now>self.finish_at:self.reason='已到本轮时间或计算单元上限，保留已完成段落'
            elif now>=next_meter:
                next_meter=now+26
                try:
                    b,r,n=meter(self.client)
                    self.update(active=n>0,balance=b)
                    if self.baseline:
                        listing=self.client.list_assignments()
                        others={x.endpoint for x in listing if x.endpoint!=self.endpoint}
                        if (len(listing)!=n or others-self.baseline or
                            not any(x.endpoint==self.endpoint for x in listing) or
                            abs(r-n*self.rate)>.02):self.reason='Colab 的运行实例或费率发生变化'
                    elif n!=1 or not 0<r<=self.rate+.02:self.reason='Colab 的运行实例或费率发生变化'
                    if b<=self.floor+max(.075,self.rate*.045):self.reason='接近本轮预算，已停止新请求'
                    bad=0
                except Exception:
                    bad+=1
                    if bad>=3:self.reason='无法持续核对计费，已停止新请求'
            if self.reason:
                self.stopping.set()
                self.release()
                return
    def allocate(self):
        if self.lease.exists():raise ValueError('上一次实例尚未确认释放，请先检查并结束该实例')
        budget,rate,active=meter(self.client)
        self.update('核对 Colab 用量',balance=budget,before=budget)
        existing=self.client.list_assignments()
        if active or rate or existing:
            if not (self.parallel_t4 and active==len(existing)==1 and 0<rate<=2 and
                    existing[0].accelerator==Accelerator.T4 and existing[0].machine_shape==Shape.STANDARD):
                raise ValueError('已有其他 Colab 实例在运行。为避免干扰，本次没有申请显卡')
            self.baseline={existing[0].endpoint}
            self.update(otherActive=1,baselineRate=rate)
        baseline_rate=rate
        self.floor,cap=spec.limits(self.units,self.reserve,budget)
        if self.baseline:
            # Separate per-job elapsed cap and an even more conservative ACCOUNT balance stop.
            self.floor=max(self.reserve,budget-2*cap)
        if self.stop_requested():raise InterruptedError()
        self.update('正在申请一台 T4',cap=round(cap,3))
        ref=uuid.uuid4();self.allocated_at=time.monotonic()
        args=(ref,Variant.GPU,Accelerator.T4,Shape.STANDARD)
        try:
            a=self.client.assign(ref,variant=Variant.GPU,accelerator=Accelerator.T4,shape=Shape.STANDARD)
        except Exception as exc:
            response=getattr(exc,'response',None)
            status=getattr(response,'status_code',None)
            self.update(allocationError=type(exc).__name__)
            if type(exc).__name__=='TooManyAssignmentsError':
                raise RuntimeError('Colab 已达到并发实例上限，请在其他任务结束后重新预览并继续')
            if type(status) is int:self.update(allocationStatus=status)
            time.sleep(4)
            a=self.client._get_assignment(*args)
            if not isinstance(a,Assignment):
                if status==429:raise RuntimeError('Colab 暂时限制了显卡数量或请求次数，请稍后再试')
                if status==403:raise RuntimeError('当前 Colab 账户未获准使用 T4，请检查运行时权限')
                raise RuntimeError('Colab 暂时没有分配 T4，请稍后重新确认')
        if a.endpoint in self.baseline:raise RuntimeError('Colab 未提供独立实例，原有实例保持不动')
        self.endpoint=a.endpoint
        spec.atomic(self.lease,dict(ref=str(ref),hash=owned_hash(self.endpoint),when=int(time.time())))
        for trial in range(5):
            if self.stop_requested():raise InterruptedError()
            listed=self.client.list_assignments()
            balance,rate,n=meter(self.client)
            if n==len(listed) and any(x.endpoint==self.endpoint for x in listed) and rate>0:break
            time.sleep(3)
        ours=next((q for q in listed if q.endpoint==self.endpoint),None)
        others={x.endpoint for x in listed if x.endpoint!=self.endpoint}
        if (len(listed)!=n or others-self.baseline or ours is None or ours.accelerator!=Accelerator.T4 or
            ours.machine_shape!=Shape.STANDARD or self.baseline and abs(rate-n*baseline_rate)>.02):
            raise RuntimeError('分配的 Colab 会话不符合约定，已停止发送文字')
        rate=rate/len(listed)
        self.rate=rate
        self.finish_at=self.allocated_at+spec.seconds(cap,rate)
        if self.finish_at<time.monotonic()+90 or balance<=self.floor:raise RuntimeError('计费余额不足，已停止发送文字')
        self.update('已连接 Colab T4',balance=balance,allocated=True,active=True,rate=rate,seconds=int(self.finish_at-self.allocated_at))
        threading.Thread(target=self.guard,daemon=True).start()
        return ours
    def recover(self):
        if not self.lease.exists():return
        record=spec.read(self.lease)
        ref=uuid.UUID(record['ref'])
        client=self.client
        owned=next((a for a in client.list_assignments() if owned_hash(a.endpoint)==record['hash']),None)
        if owned:
            a=client._get_assignment(ref,Variant.GPU,Accelerator.T4,Shape.STANDARD)
            if not isinstance(a,Assignment) or a.endpoint!=owned.endpoint:raise ValueError('无法证实这是印页创建的实例，未进行操作')
            self.endpoint=owned.endpoint
            if not self.release():raise ValueError('无法确认上一次实例已释放')
        self.lease.unlink(missing_ok=True)
    def translate(self,assignment,script):
        folder='/content/yinye_'+uuid.uuid4().hex[:16]
        session=session_for(assignment)
        fs=ContentsClient(session)
        data=spec.encoded(self.pending)
        if self.stop_requested() or self.stopping.is_set():raise InterruptedError()
        if hashlib.sha256(data).hexdigest()!=self.preview_id:raise ValueError('待发清单已变化')
        code=launch_code(folder,script,data,max(30,self.finish_at-time.monotonic()-42))
        self.update('向临时实例发送预览过的文字')
        with tempfile.TemporaryDirectory(dir=self.base)as td:
            payload=Path(td)/'text.txt'
            payload.write_bytes(data)
            fs.upload(str(payload),folder+'.txt')
        if self.stop_requested() or self.stopping.is_set():raise InterruptedError()
        ready=threading.Event();end=threading.Event()
        runtime=ColabRuntime(session.url,session.token)
        def observe(item):
            if item.get('output_type')=='stream' and 'yinye-ready' in item.get('text',''):ready.set()
        def notebook():
            try:
                output=runtime.execute_code(code,timeout=190,output_hook=observe)
                if any(i['output_type']=='error' for i in output):end.set()
            except Exception:pass
            finally:
                try:runtime.stop(shutdown_kernel=False)
                except Exception:pass
        threading.Thread(target=notebook,daemon=True).start()
        allowed={r['id']for r in self.pending}
        pointer=len(self.answers);miss=0;start=time.monotonic();latest=start;mark=None
        self.update('启动临时笔记本')
        while not self.stopping.wait(5 if not ready.is_set() or time.monotonic()-start<90 else 12):
            if end.is_set() and not ready.is_set():raise RuntimeError('云端笔记本启动失败')
            now=time.monotonic()
            try:
                state=json.loads(text_file(fs,folder+'/stage.txt'))
                n=int(state['count']);stage=state['stage']
                if not 0<=n<=len(self.pending):raise ValueError('云端返回了错误的段落数量')
                if n>len(self.answers)-pointer:
                    first=(len(self.answers)-pointer)//60
                    for chunk in range(first,(n-1)//60+1):
                        chunk_text=text_file(fs,folder+'/rows%05d.txt'%chunk)
                        merge(chunk_text,allowed,self.answers)
                        spec.checkpoint(self.sent,self.token,self.answers)
                    if len(self.answers)-pointer<n:raise OSError('incomplete batch')
                miss=0
            except Exception as exc:
                miss+=1
                if miss>=2 and miss%2==0:
                    same=self.allocated(self.client)
                    if same is None:raise RuntimeError('Colab 实例已断开，可继续剩余段落')
                    fs=ContentsClient(session_for(same))
                if miss>=7 or end.is_set() and miss>=2:raise RuntimeError('暂时无法取回云端结果，已保留本机收到的段落') from exc
                continue
            if (stage,n)!=mark:mark=(stage,n);latest=now
            if now-latest>(1050 if stage in ('starting','download','checksum','loading') else 480):
                raise RuntimeError('云端长时间没有进展，已停止本次翻译')
            self.update(stage_label(stage),stage=stage,cloudSeconds=state.get('elapsed',0),failed=state.get('failed',0))
            if stage=='error':raise RuntimeError(stage_label(state.get('problem'))+'失败，请稍后重新尝试')
            if stage in ('finished','limit') or len(self.answers)==len(self.rows):break
        if len(self.answers)!=len(self.rows):
            if self.stop_requested():raise InterruptedError()
            raise RuntimeError(self.reason or '部分段落尚未完成，请预览后继续剩余段落')
    def execute(self):
        if not self.pending and not self.lease.exists():
            self.update('本机已有全部云端译文',released=True)
            return
        script=self.protocol.program()
        compile(script,'runtime_cell','exec')
        self.update('连接已登录的 Colab CLI')
        self.client=connect()
        if self.lease.exists():
            self.recover()
            if not self.pending:
                self.update('已确认上次实例释放',released=True)
                return
        try:
            a=self.allocate()
            self.translate(a,script)
        finally:
            self.stopping.set()
            if self.endpoint is not None:
                try:self.update('正在释放本次 T4')
                finally:
                    if not self.release():raise RuntimeError('无法确认实例已释放，请在 Colab 检查运行时')
            if self.report.get('allocated'):
                try:
                    b,r,n=meter(self.client)
                    self.update(after=b,balance=b,remaining=n,rate=0)
                except Exception:pass
        self.update('已取回全部译文并释放显卡')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('uid')
    p.add_argument('--confirmed',required=True)
    p.add_argument('--preview',required=True)
    p.add_argument('--units',type=float,required=True)
    p.add_argument('--reserve',type=float,default=0)
    p.add_argument('--parallel-t4',action='store_true',help='仅允许已确认费率相同的另一台 T4 继续独立运行')
    p.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    if not re.fullmatch('[a-f0-9]{64}',a.preview):raise ValueError('需要先核对发送预览')
    job=Job(a.uid,a.confirmed,a.units,a.reserve,a.preview,a.parallel_t4)
    spec.limits(a.units,a.reserve,a.reserve+a.units)
    if a.dry_run:
        launch_code('/content/yinye_'+'1'*16,spec.program(),spec.encoded(job.pending),3900)
        print('OK',spec.MODEL,len(job.pending),'text segments',len(spec.encoded(job.pending)),'bytes')
        return 0
    try:
        with open(os.devnull,'w') as devnull,contextlib.redirect_stdout(devnull),contextlib.redirect_stderr(devnull):
            job.execute()
    except InterruptedError:
        job.update('已暂停',paused=True)
        return 2
    except Exception as exc:
        # Exceptions in HTTP libraries may contain private endpoint URLs. Never echo them.
        text=str(exc) if type(exc) in (RuntimeError,ValueError) else ''
        if not text or len(text)>120 or not re.search('[\u3400-\u9fff]',text) or re.search('https?://|[A-Za-z0-9=_-]{24,}',text):
            text='Colab 连接失败。请确认 CLI 已登录，稍后再试。'
        if job.lease.exists():text='尚未确认实例释放，请在 Colab 检查运行时。'+text
        job.update('云端处理未完成',error=text,kind=type(exc).__name__)
        return 1
    return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print('无法核对本次云端授权或暂存数据。',type(exc).__name__)
        sys.exit(1)
