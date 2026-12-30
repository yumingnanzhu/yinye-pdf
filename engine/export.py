"""Render all pages and verify the saved text layer before replacing the last good edition."""
from __future__ import annotations
import time, re, json, os, sys, uuid, tempfile
from pathlib import Path
from collections import Counter
from scan import ROOT, CACHE,fitz,cv2,np,read,store,pixels,digest,replace_with_retry
from plates import source_page,erase
from typeset import review,compose,paint,glyph,ink_boxes,overlap_ink
from typefaces import FACES
from layout import area,inter,check_recognition
import refine,continuation,reading_links
OUTPUT=ROOT/'output'/'pdf'
def signature(s):return ''.join(re.findall('[\u3400-\u9fff]',s))
def check_accounting(fr):
    check_recognition(fr)
    for b in fr['blocks']:
        if not b.get('retain') and not b.get('zh','').strip():raise ValueError('缺少译文 '+str(b['id']))
def geometry(fr):
    w,h=fr['size'];problems=[];stack=[];n=0
    for b in fr['blocks']:
        for box,size in ink_boxes(b['runs']):
            n+=1
            if box[0]<-.01 or box[2]>w+.05 or box[1]<0 or box[3]>h:problems.append([b['id'],'超出页面'])
            if not b.get('overprint') and any(area(inter(box,photo))>max(3,area(box)*.02) for photo in fr['photos']):problems.append([b['id'],'压图'])
            stack.append((box,b['id'],size))
    stack.sort(key=lambda item:item[0][1])
    for i,(box,j,size) in enumerate(stack):
        for k in range(i+1,len(stack)):
            b,p,s=stack[k]
            if b[1]>=box[3]:break
            if p==j:continue
            if overlap_ink(box,size,b,s):problems.append([j,p,'重叠'])
    return n,problems
def edition_frame(work,no,fr=None,personal=True,settings=None):
    """Apply saved text-only layers; shared by export and draft search."""
    from cloud_plan import selection
    if settings is None:
        path=work/'quality.json'
        settings=read(path) if path.exists() else {'enhance':True}
    source=selection(work,settings)
    if fr is None:fr=read(source/'zh'/f'{no:03}.json')
    if source==work and settings.get('enhance'):refine.apply(fr,work,no)
    if settings.get('forecast_terms',True):
        from weather_tables import forecast_term
        for b in fr['blocks']:
            localized=forecast_term(b)
            if localized and localized!=b.get('zh'):
                b['term_original']=b.get('zh','')
                b['zh']=localized
    chat=refine.conversation_ids(fr['blocks'],fr.get('base',20))
    from editor_checks import editorial_cues
    from edition_checks import percentage_cues,paper_cues
    for group in refine.groups(fr['blocks']):
        src=refine.join_text([b['src']for b in group])
        text=''.join(b['zh']for b in group)
        role='dialogue' if len(group)==1 and group[0]['id'] in chat else group[0]['role']
        tags=[] if refine.literal(src,role)==text else refine.issues(src,text,role)
        if settings.get('editorial_cues',True):
            tags.extend(flag for flag in editorial_cues(src,text,role) if flag not in tags)
            if role in ('body','title','sub','caption','small','dialogue'):
                tags.extend(flag for flag in percentage_cues(src,text) if flag not in tags)
        for block in group:
            block['flags']=tags+[x for x in block.get('flags',[]) if x=='识别待核']
    continuation.apply(fr,source,no)
    review(fr,work,no,personal)
    if settings.get('editorial_cues',True):
        from paper_names import flag_variants
        flag_variants(fr['blocks'])
        paper_cues(fr['blocks'])
    return fr

def render_page(out,p,work,no,img=None,fr=None,personal=True,settings=None):
    if img is None:img=pixels(p)
    fr=edition_frame(work,no,fr,personal,settings)
    fr['finish_ink']=(settings or {}).get('finish_ink',True) and fr.get('method')!='原生文字'
    fr['balance_ends']=(settings or {}).get('balance_ends',True)
    fr['optical_spacing']=(settings or {}).get('optical_spacing',True)
    fr['inline_labels']=(settings or {}).get('inline_labels',True) and fr.get('method')!='原生文字'
    raw=work/fr.get('mode','small')/f'{no:03}.json'
    inspect=None
    check_ends=fr.get('method')!='原生文字' and any(len(b['ids'])==len(b['lines'])==1
                  and not b.get('overprint') and not b.get('retain') for b in fr['blocks'])
    inspect_imprint=fr['finish_ink'] and (settings or {}).get('credit_templates',True)
    record=read(raw) if raw.is_file() and (fr['preserved'] or check_ends or inspect_imprint) else None
    if record and fr['preserved']:
        from layout import kept_rectangles
        fr['preserve_boxes']=kept_rectangles(fr,record['items'])
    if record and inspect_imprint and record.get('method')!='原生文字':
        from printed_credit import inside_line
        inside_line(img,fr,record['items'])
    if record and check_ends and record.get('method')!='原生文字':
        from input_pdf import unfinished_lines
        def inspect(regions):
            if regions:
                missed=unfinished_lines(fr,record['items'],regions,record.get('native',0))
                count=len(missed)
                if missed and (settings or {}).get('credit_templates',True):
                    from printed_credit import resolve
                    missed=resolve(img,fr,record['items'],missed)
                if missed:fr.setdefault('gaps',[]).extend(missed)
                return count!=len(missed)
    check_accounting(fr)
    from plates import align_edges
    align_edges(img,fr)
    page=source_page(out,p,img,fr)
    erase(page,img,fr,inspect)
    compose(fr,img)
    missing=paint(page,fr)
    lines,collisions=geometry(fr)
    cnt=Counter(reason for _,reason in fr['preserved'])
    summary={'page':no,'size':list(fr['size']),'ocr':fr['raw_count'],'translated_frames':sum(not b.get('retain') for b in fr['blocks']),'kept':dict(cnt),'photos':len(fr['photos']),'printed_lines':lines,'geometry':collisions,'missing_glyphs':missing,'reviewed':sum(bool(b.get('reviewed')) for b in fr['blocks']),'note':fr.get('note',''),'warnings':[[b['id'],list(set(b.get('flags',[])))] for b in fr['blocks'] if b.get('flags') and not b.get('retain')]}
    if not summary['translated_frames']:summary['warnings'].append([0,['未检出可译文字，已保留原页']])
    summary['gaps']=[]
    if fr.get('ink_edges'):summary['ink_edges']=fr['ink_edges']
    labels=[b['id']for b in fr['blocks']if b.get('inline_label')]
    if labels:
        summary['inline_labels']=labels
        summary['printed_lines']-=len(labels)
    summary['verified_credits']=[dict(b['verified_credit'],printed=b.get('zh',''))for b in fr['blocks']if b.get('verified_credit')]
    for gap in fr.get('gaps',[]):
        if 'fragment' not in gap and any((b.get('manual') or b.get('reviewed')) and area(inter(gap['b'],b['b']))>=.60*area(gap['b'])
               and not b.get('retain') and b.get('zh','').strip()for b in fr['blocks']):continue
        summary['gaps'].append(gap)
        summary['warnings'].append([-len(summary['gaps']),['疑似漏识'+gap['label']+'，原样保留，请核对']])
    summary['base_method']=fr['base_method']
    summary['rescued']=sum(bool(b.get('rescued')) for b in fr['blocks'])
    return fr,summary
def subset_save(doc,path,used=None):
    # Use the actual written Unicode code points, avoiding compatibility-ideograph
    # aliases for common characters such as 年 and 了 in default reverse cmaps.
    maps={}
    for p in doc:
        for ref,_,_,_,name,_ in p.get_fonts():
            if name not in FACES:continue
            maps.setdefault(name,[set(),set()])[0].add(ref)
        content=p.read_contents()
        for face,show in re.findall(rb'/(' + b'|'.join(x.encode() for x in FACES) + rb') [0-9.]+ Tf [^\n]+? Tm ([^\n]+?) T[jJ]',content):
            for raw in re.findall(rb'<([0-9a-f]+)>',show):
                maps[face.decode()][1].update(int(raw[i:i+4],16) for i in range(0,len(raw),4))
    from typeset import font
    for face,(refs,gids) in maps.items():
        # A font can share a glyph between ∕ and ／ (and many other Unicode
        # pairs). Give the characters that were actually drawn first priority.
        byid=dict((used or {}).get(face,{}))
        if not gids.issubset(byid):
            for c in sorted(font(face).valid_codepoints(),key=lambda c:(0 if 0x4e00<=c<=0x9fff else 1,c)):
                gid=glyph(face,chr(c))[0]
                if gid in gids and gid not in byid:byid[gid]=c
        lines=['/CIDInit /ProcSet findresource begin','12 dict begin','begincmap','/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def','/CMapName /Adobe-Identity-UCS def','/CMapType 2 def','1 begincodespacerange','<0000> <FFFF>','endcodespacerange']
        ids=sorted(byid)
        for pos in range(0,len(ids),90):
            piece=ids[pos:pos+90]
            lines.append(f'{len(piece)} beginbfchar')
            lines.extend(f'<{gid:04X}> <{chr(byid[gid]).encode("utf-16be").hex()}>' for gid in piece)
            lines.append('endbfchar')
        lines.extend(['endcmap','CMapName currentdict /CMap defineresource pop','end','end'])
        for ref in refs:
            uref=int(doc.xref_get_key(ref,'ToUnicode')[1].split()[0])
            doc.update_stream(uref,'\n'.join(lines).encode())
    doc.subset_fonts()
    doc.save(str(path),garbage=3,deflate=True,deflate_fonts=True,compression_effort=75)
def toc(fr,no):
    title=next((b['zh'] for b in fr['blocks'] if b['role']=='title' and not b.get('retain')),None)
    if not title:title=next((b['zh'] for b in fr['blocks'] if b['role'] in ('sub','rubric') and not b.get('retain')),None)
    return (f'第 {no} 页　'+' '.join((title or fr.get('note','') or '原版插图').split()))[:70]

def collect_text(fr,used):
    """Validate the complete typeset stream before saving, including folios and numbers."""
    ordered=[]
    for b in fr['blocks']:
        if b.get('retain'):continue
        target=re.sub(r'\s','',b['zh'])
        printed=re.sub(r'\s','',''.join(run[0] for run in b['runs']))
        if printed!=target:raise ValueError(f'排版后文字与译稿不一致，请检查第 {b["id"]} 个文字框')
        for row,_,_,_,face,*_ in b['runs']:
            chars=used.setdefault(face,{})
            for c in row:
                gid=glyph(face,c)[0]
                if gid:chars.setdefault(gid,ord(c))
            ordered.append(row)
    return ''.join(ordered)

def read_overlay(page):
    """Read only the new text in PDF paint order, not surviving text in preserved figures."""
    return ''.join(chr(c[0]) for span in page.get_texttrace()
                   if span['font'].split('+')[-1].startswith('YinYe ') for c in span['chars'])

def verify(path,expected,stats,stop=lambda:False):
    with fitz.open(path) as saved:
        if len(saved)!=len(expected):raise ValueError('输出与原书页数不符')
        for page,source,res in zip(saved,expected,stats):
            if stop():raise InterruptedError()
            reading_links.verify(page,res)
            if max(abs(page.rect.width-source[0]),abs(page.rect.height-source[1]))>.02:raise ValueError('页面尺寸发生改变')
            target=source[2];text=signature(page.get_text())
            res['characters']=len(text)
            left=Counter(target)-Counter(text)
            more=Counter(text)-Counter(target)
            res['lost']=sum(left.values());res['extra']=sum(more.values())
            if left or more:raise ValueError(f"第 {res['page']} 页文字层回读不一致，少 {str(left)[:120]}，多 {str(more)[:120]}")
            if len(source)>3:
                layer=read_overlay(page)
                res['overlay_symbols']=len(layer)
                res['ordered_match']=layer==source[3]
                if not res['ordered_match']:
                    # A failed OCR or font never warrants silently dropping letters or numbers.
                    compact=lambda s:re.sub(r'\s','',s)
                    if compact(layer)!=compact(source[3]) and not res['missing_glyphs']:
                        import unicodedata
                        def comparable(s):
                            return unicodedata.normalize('NFKC',compact(s).replace('∕','/'))
                        if comparable(layer)!=comparable(source[3]):
                            raise ValueError(f"第 {res['page']} 页的文字图层内容或顺序与译稿不符，已保留上一版")
                    res['warnings'].append([0,['部分符号的编码或间距需复核']])
            img=page.get_pixmap(matrix=fitz.Matrix(550/page.rect.width,550/page.rect.width),colorspace=fitz.csGRAY)
            res['blank']=bool(np.mean(np.frombuffer(img.samples,dtype=np.uint8)<200)<.0003)
            if res['blank'] and res['translated_frames']:raise ValueError(f"第 {res['page']} 页渲染为空白")
def publish(temp,outpath,work,complete=True):
    """Leave an open reader alone. Publish a separately named verified revision."""
    try:
        replace_with_retry(temp,outpath)
        return outpath
    except PermissionError:
        project=work/'project.json'
        if not (complete and outpath.is_file() and project.is_file() and
                outpath.parent.resolve()==OUTPUT.resolve()):
            raise
        info=read(project)
        if info.get('out')!=outpath.name:raise
    stem=re.sub(r'（修订 \d+）$','',outpath.stem)
    for v in range(2,10000):
        dest=outpath.with_name(f'{stem}（修订 {v}）.pdf')
        try:dest.touch(exist_ok=False)
        except FileExistsError:continue
        try:
            replace_with_retry(temp,dest)
        except Exception:
            if dest.is_file() and dest.stat().st_size==0:dest.unlink()
            raise
        info.update(out=dest.name,previous=outpath.name)
        store(project,info)
        return dest
    raise PermissionError('请释放 PDF 或清理旧的修订版后再导出')

def build(path,work,outpath,pages=None,progress=lambda a,b:None,stop=lambda:False,personal=True,settings=None):
    outpath=Path(outpath);outpath.parent.mkdir(exist_ok=True,parents=True)
    temp=outpath.with_name('.'+outpath.stem+'.'+uuid.uuid4().hex[:8]+'.part.pdf')
    stats=[];labels=[];expected=[];used={}
    navigation=reading_links.ReadingLinks()
    # A cancelled or invalid run must not change even one page of the last
    # good edition's review index. Keep the pending index next to that edition.
    staging=tempfile.TemporaryDirectory(prefix='index-',dir=work)
    pending=Path(staging.name)
    try:
        with fitz.open(path) as src,fitz.open() as out:
            fullcount=len(src)
            pages=list(pages or range(1,fullcount+1))
            if not pages:raise ValueError('没有可导出的页面')
            for i,p in enumerate(pages):
                if stop():raise InterruptedError()
                original=src[p-1]
                fr,record=render_page(out,original,work,p,personal=personal,settings=settings)
                navigation.collect(work,p,fr)
                labels.append([1,toc(fr,p),i+1])
                stats.append(record)
                store(pending/f'{p:03}.json',fr)
                ordered=collect_text(fr,used)
                expected.append((original.rect.width,original.rect.height,signature(ordered),ordered))
                progress(i+1,len(pages))
                if i%3==0:fitz.TOOLS.store_shrink(60)
            navigation.add(out,stats)
            out.set_toc(labels)
            out.set_metadata({'title':path.stem+' · 中文译本','creator':'印页 · 本地 PDF 排版翻译','subject':'机器翻译与中文排版。以原版为准。'})
            subset_save(out,temp,used)
        verify(temp,expected,stats,stop)
        if stop():raise InterruptedError()
        audit='audit.json' if pages==list(range(1,fullcount+1)) else 'preview-audit.json'
        store(pending/audit,stats)
        index=work/'print'
        index.mkdir(exist_ok=True,parents=True)
        publish(temp,outpath,work,audit=='audit.json')
        for p in pages:
            key=f'{p:03}.json'
            replace_with_retry(pending/key,index/key)
        replace_with_retry(pending/audit,work/audit)
        if settings is not None and audit=='audit.json':
            store(work/'quality.json',settings)
        return stats
    finally:
        staging.cleanup()
        if temp.exists():temp.unlink()
if __name__=='__main__':
    path=next(ROOT.glob('*.pdf'));work=CACHE/digest(path)[:16]
    pages=list(map(int,sys.argv[1:]))
    dest=ROOT/'tmp/pdfs/test.pdf' if pages else OUTPUT/(path.stem+' · 中文版.pdf')
    stats=build(path,work,dest,pages,lambda i,n:print(i,'/',n,flush=True))
    for r in stats:print(r['page'],r['characters'],r['geometry'][:4],r['missing_glyphs'],len(r['warnings']))
