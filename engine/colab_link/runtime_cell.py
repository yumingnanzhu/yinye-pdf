"""Run as an isolated child of a Google Colab notebook. No credentials or PDF are needed."""
import concurrent.futures as futures
import hashlib, json, os, pathlib, re, secrets, shutil, socket, subprocess, sys, tarfile, threading, time
from pathlib import Path
import requests

REPO='tencent/Hy-MT3-30B-A3B-GGUF'
REV='f42e8581c94e4d1b2259d6171fa199a7fae56edd'
FILENAME='Hy-MT3-30B-A3B-Q4_K_M.gguf'
MODEL_SHA='6e301af0e6d374ff16953dd61665c53e2993ef0b439e2d5ee28f1b6f6570bfea'
RELEASE='b13791'
PACKAGE='llama-'+RELEASE+'-bin-ubuntu-cuda-12.8-x64.tar.gz'
ASSETS=[(PACKAGE,'4f1c6bde675d0d5a5215e25439cc4fcbdd3aa5849ac085906ea25be13cf0b32d'),
        ('cudart-'+PACKAGE,'708c2310359df51959b7bf89f8b7bb6a9bde5be8eb1806b2686c4a6f0108e137')]
BATCH=60

def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def exact(path,wanted):
    if digest(path)!=wanted:raise ValueError('download hash mismatch')

def prompt(row,retry=0):
    s=row['src'];role=row['role'];ctx=row['context'] if retry==0 else ''
    prefix={'title':'待译内容为新闻标题。','sub':'待译内容为新闻标题。','caption':'待译内容为图注。',
            'by':'待译内容是作者署名。','credit':'待译内容是摄影或图片来源署名。',
            'dialogue':'以下内容是手机聊天记录，采用会话口吻。'}.get(role,'')
    if ctx and role=='dialogue':ctx='上一条消息：'+ctx
    if retry<2:
        cues=context_hints(s,role)
        if cues:ctx='\n'.join(cues+([ctx] if ctx else []))
    if prefix and retry<2:ctx=prefix+('\n'+ctx if ctx else '')
    if ctx:msg='〖背景信息〗\n'+ctx+'\n请结合背景信息将以下文本翻译为简体中文。\n〖待翻译文本〗\n'+s
    else:msg='将以下文本翻译为简体中文，注意只需要输出翻译后的结果，不要额外解释：\n'+s
    return dict(messages=[dict(role='user',content=msg)],temperature=[.7,.28,.16][retry],
                top_p=1.,top_k=-1,repeat_penalty=1.0 if retry==0 else 1.04,
                max_tokens=min(960,max(87,int(len(s)*.87)+55+retry*55)),seed=146+retry,
                stream=False,cache_prompt=True)

def invalid(src,t):
    if (not t or len(t)>3600 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|</?think>|<｜|〖(?:背景信息|待翻译文本)〗|(?:上一条消息|待译原稿)[：:]|'
        r'注意只需要输出|无需额外解释|将以下文本|译文如下|以下是翻译|作为一个语言模型|请提供需要|仅供核对的译名|同篇背景（',t)):
        return 100
    size=len(src)
    if len(t)>max(size*1.25,100) or re.search(r'(.{6,45})\1{2,}',t):return 8
    if size>60 and len(t)<size*.17:return 7
    if len(src.split())>6 and not re.search(r'[\u3400-\u9fff]',t):return 5
    if set(re.findall(r'\b(?:19|20)\d\d\b',src))-set(re.findall(r'(?:19|20)\d\d',t)):return 3
    return 0

def prepare(root,signal):
    os.environ.update(HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_DISABLE_PROGRESS_BARS='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
                      HF_HUB_DOWNLOAD_TIMEOUT='90',HF_HUB_ETAG_TIMEOUT='25',HF_XET_HIGH_PERFORMANCE='1',HF_HUB_DISABLE_SYMLINKS_WARNING='1')
    from huggingface_hub import hf_hub_download
    def install(record):
        name,sha=record;dest=root/name
        for attempt in range(3):
            try:
                with requests.get('https://github.com/ggml-org/llama.cpp/releases/download/'+RELEASE+'/'+name,stream=True,timeout=70) as r:
                    r.raise_for_status()
                    with dest.open('wb')as f:
                        for chunk in r.iter_content(2**21):f.write(chunk)
                exact(dest,sha);return dest
            except requests.RequestException:
                if attempt==2:raise
                time.sleep(3)
    def weights():
        for attempt in range(2):
            try:
                dest=Path(hf_hub_download(REPO,FILENAME,revision=REV,local_dir=root,token=False))
                break
            except Exception:
                if attempt:raise
                time.sleep(4)
        signal('checksum')
        if dest.stat().st_size!=19502694048:raise ValueError('invalid size')
        exact(dest,MODEL_SHA)
        return dest
    signal('download')
    with futures.ThreadPoolExecutor(3) as pool:
        model=pool.submit(weights)
        for dest in pool.map(install,ASSETS):
            with tarfile.open(dest)as bundle:bundle.extractall(root,filter='data')
        exe=next(root.rglob('llama-server'));exe.chmod(0o755)
        libs=set(str(p.parent) for p in root.rglob('*.so*'))
        env={**os.environ,'LD_LIBRARY_PATH':':'.join(sorted(libs))+':'+os.environ.get('LD_LIBRARY_PATH','')}
        check=subprocess.run([str(exe),'--list-devices'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=55)
        if check.returncode or 'CUDA0' not in check.stdout:raise RuntimeError('CUDA unavailable')
        local=model.result()
    return exe,env,local

def generate(root,rows,signal,write,expire):
    hardware=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader,nounits'],text=True).strip()
    if 'T4' not in hardware or int(hardware.split(',')[1])<14500:raise RuntimeError('unexpected device')
    if shutil.disk_usage('/content').free<29*10**9:raise RuntimeError('insufficient space')
    exe,env,local=prepare(root,signal)
    signal('loading')
    key=secrets.token_hex(19)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url='http://127.0.0.1:'+str(port)
    auth={'Authorization':'Bearer '+key}
    opts=[str(exe),'-m',str(local),'-ngl','auto','--host','127.0.0.1','--port',str(port),'--api-key',key,'--offline','--no-webui',
          '-np','2','-c','4096','-fa','on','--jinja','--no-warmup','-b','512','-ub','256','--cache-ram','0','--reasoning','off',
          '--fit','on','--fit-target','768','--fit-ctx','4096','-t','2','-tb','2']
    proc=subprocess.Popen(opts,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    try:
        for _ in range(465):
            if proc.poll() is not None:raise RuntimeError('model load failed')
            try:
                if requests.get(url+'/health',headers=auth,timeout=1).status_code==200:break
            except requests.RequestException:pass
            time.sleep(1)
        else:raise TimeoutError('load timeout')
        signal('translating')
        def translate(row):
            choices=[]
            for attempt in range(3):
                if time.monotonic()>=expire:break
                try:
                    r=requests.post(url+'/v1/chat/completions',headers=auth,json=prompt(row,attempt),timeout=250)
                    r.raise_for_status();answer=r.json()['choices'][0]
                    if answer['finish_reason']!='stop':continue
                    value=answer['message']['content'].strip()
                    if not value:continue
                except (requests.RequestException,KeyError,TypeError,ValueError):continue
                score=invalid(row['src'],value)
                if score<100 and caution(row['src'],value,row['role']):score+=6
                if score==0:return value
                if score<100:choices.append((score,attempt,value))
            return min(choices)[-1] if choices else ''
        # Emit small append-only result chunks. Every success survives an interrupted notebook.
        with futures.ThreadPoolExecutor(2) as pool:
            pending={};queue=iter(rows)
            while time.monotonic()<expire:
                while len(pending)<4 and (row:=next(queue,None)) is not None:
                    pending[pool.submit(translate,row)]=row['id']
                if not pending:break
                done,_=futures.wait(pending,return_when=futures.FIRST_COMPLETED,timeout=15)
                for f in done:
                    i=pending.pop(f)
                    write(i,f.result())
                if proc.poll() is not None:raise RuntimeError('model server ended')
        signal('finished' if time.monotonic()<expire else 'limit')
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=14)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()

def run(root,rows,seconds):
    root=Path(root)
    start=time.monotonic();lock=threading.Lock()
    state={'stage':'starting','count':0,'failed':0}
    def notify():
        tmp=root/'stage.part'
        tmp.write_text(json.dumps(dict(**state,elapsed=round(time.monotonic()-start))),encoding='utf8')
        tmp.replace(root/'stage.txt')
    def signal(name):
        with lock:
            state['stage']=name;notify()
    def write(i,value):
        with lock:
            if value:
                chunk=state['count']//BATCH
                with (root/('rows%05d.txt'%chunk)).open('a',encoding='utf-8')as log:
                    log.write(json.dumps([i,value],ensure_ascii=True)+'\n')
                state['count']+=1
            else:state['failed']+=1
            notify()
    closing=threading.Event()
    def beat():
        while not closing.wait(18):
            with lock:notify()
            print('running',state['stage'],state['count'],flush=True)
    threading.Thread(target=beat,daemon=True).start()
    try:
        signal('starting')
        generate(root,rows,signal,write,start+seconds)
    except Exception as exc:
        with lock:
            state['problem']=state['stage']
            state['error']=type(exc).__name__
            state['stage']='error';notify()
        raise
    finally:closing.set()

if __name__=='__main__':
    if not re.fullmatch(r'/content/yinye_[a-f0-9]{16}',sys.argv[1]):raise ValueError('not a disposable Colab runtime')
    folder=Path(sys.argv[1])
    exact(folder/'input.txt',sys.argv[2])
    run(folder,json.loads((folder/'input.txt').read_bytes()),int(sys.argv[3]))
