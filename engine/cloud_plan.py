"""Create a preview using local layout data. This module has no network or model client."""
from __future__ import annotations
import copy, hashlib, json, os, re, time
from pathlib import Path
from colab_link import spec
from scan import ROOT,fitz,read,store
from project import valid_source
from layout import join_text
import translate as mt
import continuation

def plain(value):
    return re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f]', ' ', value)).strip()

def neighbors(blocks,group,role,ctx):
    """Only text in the same column, without crossing a heading, a gutter or a timestamp."""
    if len(group)==1 and group[0].get('auto_cell'):return plain(ctx)[:180]
    if role=='dialogue':
        return plain(ctx.partition('上一条消息：')[2])[-156:]
    if role in ('title','sub'):
        return plain(ctx)[:285]
    if role!='body' or re.search(r'(?i)@|\b(?:[a-z0-9-]+\.)+(?:com|org|net)\b|\bprices? in\b|©',group[0]['src']):return ''
    ids={b['id'] for b in group}
    result=[]
    for before,b in [(True,group[0]),(False,group[-1])]:
        x,y,r,d=b['b'];e=max(9,b['em']);cand=[]
        for m in blocks:
            if m['id'] in ids or m.get('retain'):continue
            l,t,u,h=m['b']
            gap=y-h if before else t-d
            if not -e*.23<=gap<3.25*e or min(r,u)-max(l,x)<.57*min(r-x,u-l):continue
            if abs(x-l)>e*2.7 and abs(u-r)>e*2.7:continue
            cand.append((gap+.15*abs(x-l),m['id'],m))
        if not cand:continue
        m=min(cand)[-1];s=plain(m['src'])
        if m['role']!='body' and not (before and m['role'] in ('title','sub')):continue
        if m['role']=='body' and not .76*e<=m['em']<=e*1.27:continue
        if re.search(r'^(?:From Page|Continued|Turn to|iOS Messages|Prices? in|\d{1,2}:\d\d)|©|@|\b[a-z-]+\.(?:com|org|net)\b',s,re.I):continue
        result.append(('前文：'+s[-214:]) if before else ('后文：'+s[:200]))
    return '\n'.join(result)

def retained(work,n):
    file=ROOT/'proof'/work.name/f'{n:03}.json'
    proof=read(file) if file.exists() else {}
    path=work/'edits'/f'{n:03}.json'
    own=read(path) if path.exists() else {}
    def keep(b):
        edit=own.get(str(b['id']),{})
        if not isinstance(edit,dict) or edit.get('original',b['src'])!=b['src']:edit={}
        notes=proof.get(b['src'],{})
        if not isinstance(notes,dict):notes={}
        return edit.get('retain',notes.get('retain',False))
    return keep

def collect(work,mode,progress=lambda *a:None,stopped=lambda:False,cached_only=False):
    """OCR is a separate local step, never required again for a complete cached edition."""
    path=valid_source(work);info=read(work/'project.json')
    if mode not in ('small','tiny'):raise ValueError('无效识别选项')
    frames=[]
    reader=None
    with fitz.open(path) as doc:
        for n in range(1,info['pages']+1):
            if stopped():raise InterruptedError()
            name=f'{n:03}.json'
            loc=work/'frames'/name
            fr=read(loc) if loc.is_file() else None
            if fr is not None and fr.get('mode','small')==mode:
                progress('读取已识别的版面',n,len(doc))
                fr.setdefault('method','扫描识别')
            else:
                if cached_only:raise ValueError(f'第 {n} 页缺少已识别的版面，已停止，未启动本机识别')
                if reader is None:
                    from input_pdf import Reader
                    reader=Reader(work,mode)
                progress('读取原页',n,len(doc))
                fr=reader.page(doc[n-1],n,lambda phase:progress(phase,n,len(doc)),stopped)
            fr['mode']=mode
            frames.append(fr)
    return frames

def compose(work,frames):
    """The private layout map stays here. Only wire rows go to the Colab bridge."""
    mt.use_glossary(work)
    specs=[];jumps=[];folios={};rows=[];numbers={};targets=[]
    for n,fr in enumerate(frames,1):
        keep=retained(work,n)
        for b in fr['blocks']:
            if keep(b):b['retain']=True
        visible=[b for b in fr['blocks'] if not b.get('retain')]
        byid={b['id']:b for b in fr['blocks']}
        for group,s,role,ctx in mt.jobs_for(work,n,dict(fr,blocks=visible)):
            ids=[b['id']for b in group]
            if len(group)>1:
                for b in group:b['chain']=ids
            ctx=neighbors(visible,group,role,ctx)
            specs.append(dict(page=n,ids=ids,src=s,role=role,ctx=ctx,fixed=mt.literal(s,role) or ''))
        for b in byid.values():
            if b.get('retain'):
                specs.append(dict(page=n,ids=[b['id']],src=b['src'],role=b['role'],ctx='',fixed=b['src']))
        found=list(continuation.jumps(fr,n))
        if found:
            raw=work/fr['mode']/f'{n:03}.json'
            folios[n]=continuation.folio(fr,read(raw)['items'] if raw.exists()else [])
            jumps.extend(found)
    pairs,unresolved=continuation.resolve(jumps,folios)
    for a,b in pairs:
        s=join_text([a['src'],b['src']])
        if len(s)>1300:unresolved.append(a);continue
        specs.append(dict(page=a['page'],ids=[a['id']],src=s,role='body',ctx='',fixed='',link=[a,b]))
    for job in specs:
        parts=[]
        if not job['fixed']:
            cleaned=plain(job['src'])
            if not cleaned:raise ValueError('发现空的待译文字，请检查识别结果')
            seq=mt.split_long(cleaned,754)
            for k,part in enumerate(seq):
                ctx=job['ctx']
                if len(seq)>1:
                    ctx='\n'.join(x for x in ('前文：'+seq[k-1][-172:] if k else '', '后文：'+seq[k+1][:168] if k+1<len(seq) else '') if x)
                role='small' if job['role']=='weather' else job['role'] if job['role'] in spec.ROLES else 'body'
                key=(role,part,ctx)
                if key not in numbers:
                    i=len(rows)+1;numbers[key]=i
                    rows.append(dict(id=i,role=role,src=part,context=ctx))
                    targets.append([job['page'],job['ids']])
                parts.append(numbers[key])
        job['parts']=parts
        del job['ctx']
    spec.validate(rows)
    return rows,dict(frames=frames,jobs=specs,unresolved=unresolved,targets=targets)

def compatible_answers(rows,previous,results):
    """Look up a completed translation by every input to the pinned model.
    The caller must verify both document identity and the model/program stamp.
    Row IDs and page numbers are local addressing, not linguistic context.
    """
    def key(r):return r['role'],r['src'],r['context']
    available={key(r):results[r['id']] for r in previous if r['id']in results}
    return {r['id']:available[key(r)] for r in rows if key(r)in available}

def reuse_previous(work,base,token,rows,source):
    latest=work/'colab/plan.json'
    if not latest.is_file():return 0
    previous=spec.read(latest)
    before=previous.get('token')
    if not isinstance(before,str) or not re.fullmatch('[a-f0-9]{64}',before):return 0
    other=work/'colab'/before
    if (other/'lease.json').is_file() and before!=token:
        raise ValueError('上次云端任务的实例尚未确认释放，请先核对运行状态')
    if before==token or previous.get('source')!=source:return 0
    if not (other/'results.json').is_file() or not (other/'rows.json').is_file():return 0
    try:
        # A model, prompt or protocol update changes the stamp. Never count
        # older-model responses as receiving output from the new model.
        old=spec.verified(other/'rows.json',before)
        answers=spec.results(other/'results.json',before,len(old))
    except (ValueError,TypeError,KeyError,AttributeError):
        return 0
    if (base/'lease.json').is_file():return 0
    dest=base/'results.json'
    known=spec.results(dest,token,len(rows))
    additions={k:v for k,v in compatible_answers(rows,old,answers).items()if k not in known}
    if additions:spec.checkpoint(dest,token,{**known,**additions})
    return len(additions)

def prepare(work,mode='small',progress=lambda *a:None,stopped=lambda:False,cached_only=False):
    frames=collect(work,mode,progress,stopped,cached_only)
    if stopped():raise InterruptedError()
    from layout import check_recognition
    for n,frame in enumerate(frames,1):
        try:check_recognition(frame)
        except (KeyError,TypeError,ValueError) as exc:
            raise ValueError(f'第 {n} 页识别记录有重复或缺失，尚未发送任何内容') from exc
    rows,layout=compose(work,frames)
    token=spec.stamp(rows);base=work/'colab'/token
    source=read(work/'project.json')['sha']
    reused=reuse_previous(work,base,token,rows,source)
    spec.atomic(base/'rows.json',rows)
    spec.atomic(base/'map.json',layout)
    state=dict(token=token,mode=mode,source=source,size=len(rows),reused=reused,
               letters=sum(len(r['src']) for r in rows),context=sum(len(r['context']) for r in rows),
               fixed=sum(bool(j['fixed']) for j in layout['jobs']),jumps=sum('link' in j for j in layout['jobs']),
               mapping=hashlib.sha256(spec.encoded(layout)).hexdigest())
    spec.atomic(work/'colab/plan.json',state)
    return state

def current(work,token=None):
    state=spec.read(work/'colab/plan.json')
    if state['source']!=read(work/'project.json')['sha'] or token is not None and state['token']!=token:
        raise ValueError('待发送的文字发生变化，请重新预览')
    token=state['token']
    if not isinstance(token,str) or not re.fullmatch('[a-f0-9]{64}',token):raise ValueError('待发清单无效')
    base=work/'colab'/token
    rows=spec.verified(base/'rows.json',token)
    layout=spec.read(base/'map.json')
    if hashlib.sha256(spec.encoded(layout)).hexdigest()!=state['mapping'] or len(layout['targets'])!=len(rows):
        raise ValueError('本地排版记录已更改，请重新准备')
    answers=spec.results(base/'results.json',token,len(rows))
    return state,base,rows,layout,answers

def preview(work):
    state,base,rows,layout,answers=current(work)
    # Include every character destined for Colab. Map page numbers only in the local preview.
    pending=[dict(row=r,page=layout['targets'][r['id']-1][0]) for r in rows if r['id'] not in answers]
    preview=hashlib.sha256(spec.encoded([x['row']for x in pending])).hexdigest()
    return dict(**state,model=spec.MODEL,completed=len(answers),pending=pending,
                preview=preview,lease=(base/'lease.json').is_file())

def assemble(work,token,*,phrases=True):
    """Build a new, complete set of pages. Missing output never falls back to English or local inference."""
    import refine
    state,base,rows,layout,answers=current(work,token)
    if len(answers)!=len(rows):raise ValueError(f'云端只返回了 {len(answers)} / {len(rows)} 段，已保留进度，未替换原文件')
    pages=layout['frames']
    idx={(n,b['id']):b for n,fr in enumerate(pages,1)for b in fr['blocks']}
    cloud=base/'book'/work.name
    seen=set();joins=dict(revision=1,pairs=[],check=list(layout['unresolved']))
    for job in layout['jobs']:
        if job['fixed']:t=job['fixed']
        else:
            t=''.join(mt.normalize(answers[i],rows[i-1]['src']) for i in job['parts'])
            if not t.strip() or '额外说明' in mt.quality(job['src'],t):
                raise ValueError(f"第 {job['page']} 页返回了无效译文，没有替换原文件")
        if 'link' in job:
            a,b=job['link']
            split=continuation.divide_pair(a,b,t,phrases=phrases)
            flags=refine.issues(job['src'],t,'body')
            if not split or any(f in flags for f in ('无中文','空译文','译文偏短','额外说明','疑似重复','联系方式待核','年份待核')):
                joins['check'].append(a);continue
            x,y=split
            if b['prefix']:
                heading=mt.literal(b['prefix'],'nav')
                if not heading:joins['check'].append(a);continue
                y=heading+'\n'+y
            joins['pairs'].append(dict(start=dict(a,zh=x),end=dict(b,zh=y),flags=flags))
            continue
        keys=[(job['page'],k)for k in job['ids']]
        parts=mt.divide(t,[len(idx[k]['src'])for k in keys])
        if len(parts)!=len(keys) or not all(x.strip() for x in parts):
            raise ValueError('跨栏译文过短，无法安全分配，请检查第 '+str(job['page'])+' 页')
        for key,zh in zip(keys,parts):
            if key in seen:raise ValueError('同一文字块重复接收云端译文')
            seen.add(key);b=idx[key]
            b.update(zh=zh,flags=['识别待核'] if b.get('conf',1)<.83 else [])
    if seen!=set(idx):raise ValueError('有文字块未收到译文，保留原文件')
    for n,fr in enumerate(pages,1):
        fr.update(version=spec.PROTOCOL,cloud=token)
        store(cloud/'zh'/f'{n:03}.json',fr)
    store(cloud/'continuations.json',joins)
    store(cloud/'ready.json',dict(stamp=token,pages=len(pages),completed=len(answers)))
    return cloud

def selection(work,settings=None):
    if settings is None:settings=read(work/'quality.json') if (work/'quality.json').is_file() else {}
    if settings.get('provider')!='colab':return work
    token=settings.get('token','')
    if not re.fullmatch('[a-f0-9]{64}',token):raise ValueError('云端译本编号无效')
    cloud=work/'colab'/token/'book'/work.name
    if not (cloud/'ready.json').is_file() or read(cloud/'ready.json').get('stamp')!=token:
        raise ValueError('云端译文不完整，请继续上次任务')
    return cloud
