"""Minimal wire format. The bridge only sees numbered fragments and their linguistic context."""
from __future__ import annotations
import hashlib, json, math, os, re, time, uuid
from pathlib import Path

MODEL='Hy-MT3-30B-A3B-Q4_K_M'
PROTOCOL='yinye-colab-v1.2/'+MODEL
ROLES={'body','sub','title','caption','by','credit','rubric','running','nav','small','dialogue','market'}
MAX_ROWS=150000

def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False).encode('utf8')

def read(path):
    return json.loads(Path(path).read_bytes())

def atomic(path,value):
    path=Path(path);path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex[:10]+'.part')
    try:
        tmp.write_bytes(encoded(value))
        for i in range(14):
            try:tmp.replace(path);break
            except PermissionError:
                if i==13:raise
                time.sleep(.05)
    finally:tmp.unlink(missing_ok=True)

def safe_text(s,limit):
    return (type(s) is str and 0<len(s)<=limit and bool(s.strip()) and
            not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]',s))

def validate(rows):
    if type(rows) is not list or len(rows)>MAX_ROWS:raise ValueError('待发送的文字清单过大或格式无效')
    for n,row in enumerate(rows,1):
        if (type(row) is not dict or set(row)!={'id','src','role','context'} or type(row['id']) is not int or
            row['id']!=n or row['role'] not in ROLES or not safe_text(row['src'],820) or
            (row['context']!='' and not safe_text(row['context'],480))):
            raise ValueError('第 '+str(n)+' 条云端文本不符合发送约定')
    return rows

def program():
    package=Path(__file__).resolve().parent
    return b'\n'.join((package/f).read_bytes() for f in ('language.py','runtime_cell.py'))

def stamp(rows):
    return hashlib.sha256(encoded([PROTOCOL,hashlib.sha256(program()).hexdigest(),validate(rows)])).hexdigest()

def verified(path,token):
    data=read(path)
    if type(token) is not str or not re.fullmatch('[a-f0-9]{64}',token) or stamp(data)!=token:
        raise ValueError('待发文字或模型已更改，请重新预览')
    return data

def results(path,token,count):
    if not path.is_file():return {}
    doc=read(path)
    if doc.get('stamp')!=token:raise ValueError('云端结果与当前待发文字不对应')
    out={}
    for i,t in doc['translations']:
        if type(i) is not int or i in out or not 1<=i<=count or not safe_text(t,3600):
            raise ValueError('云端结果编号重复、为空或越界，请检查翻译记录')
        out[i]=t
    return out

def checkpoint(path,token,output):
    atomic(path,dict(stamp=token,translations=sorted(output.items())))

def limits(units,floor,balance):
    if any(type(v) not in (float,int) or not math.isfinite(v) for v in (units,floor,balance)):
        raise ValueError('计算单元设置无效')
    if not .5<=units<=15 or not 0<=floor<=balance:raise ValueError('请将本次预算设在 0.5 至 15 个计算单元之间')
    effective=min(units,balance-floor)
    if effective<.5:raise ValueError('可使用余额不足，没有申请显卡')
    return max(floor,balance-effective),effective

def seconds(cap,rate):
    # Use elapsed time too. Colab balance reports are batched and may arrive late.
    if not 0<rate<=2:raise ValueError('T4 实际费率超出预期，已请求释放')
    allowance=cap*3600/rate
    reserve=max(180,min(420,allowance*.10))
    return min(4*3600,int(allowance-reserve))

def install():
    """Return only the named Colab CLI environment, never an executable from an imported document."""
    home=Path.home()
    choices=[Path(__file__).resolve().parents[2]/'runtime/colab',
             home/'AppData/Roaming/uv/tools/google-colab-cli',home/'AppData/Local/uv/tools/google-colab-cli',
             home/'pipx/venvs/google-colab-cli',home/'.local/share/uv/tools/google-colab-cli']
    for parent in choices:
        if os.name=='nt':
            exe=parent/'Scripts/python.exe'
            present=(parent/'Lib/site-packages/colab_cli/runtime.py').is_file()
        else:
            exe=parent/'bin/python'
            present=any((parent/'lib').glob('python*/site-packages/colab_cli/runtime.py'))
        if exe.is_file() and present:return exe
    return None
