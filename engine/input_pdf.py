"""Native extraction and local OCR. Both return coordinates in exactly the same space."""
from __future__ import annotations
import re,time,statistics
import cv2
from scan import fitz, pixels,lines,layout,store,read,layout_engine,ocr_engine,np
from layout import area,inter,overlap,clip,inside,width,height,arrange_page
from plates import uncovered
def native(p,img):
    h,w=img.shape[:2];sx=w/p.rect.width;sy=h/p.rect.height
    def box(r):
        a=fitz.Rect(r)*p.rotation_matrix
        return clip([round(a.x0*sx),round(a.y0*sy),round(a.x1*sx),round(a.y1*sy)],w,h)
    native=[];styles=[];vertical=0
    data=p.get_text('dict',flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
    for block in data['blocks']:
        for line in block.get('lines',[]):
            t=''.join(s['text'] for s in line['spans']).strip()
            if not t or t.count('\ufffd')>len(t)*.1:continue
            if abs(line['dir'][1])>.18:vertical+=1;continue
            b=box(line['bbox'])
            if area(b)<8:continue
            # Native font ascender boxes often overlap adjacent lines; keep the baseline.
            spans=line['spans']
            main=max(spans,key=lambda s:len(s['text']))
            size=main['size']*sy
            if not p.rotation:
                base=main['origin'][1]*sy
                b[1]=max(b[1],int(base-.88*size))
                b[3]=min(b[3],int(base+.245*size+.99))
            if area(b)<=0:continue
            native.append([t,b,1.0])
            styles.append([size,bool(main.get('flags',0)&16)])
    images=[]
    for info in p.get_image_info():
        b=box(info['bbox'])
        if area(b)>w*h*.0005:images.append(b)
    return native,styles,images,vertical
def merge_scanned(src,native):
    # Do not mix an unreliable old full-page OCR layer into a fresh recognition.
    lines=list(src)
    for t,b,s in native:
        if not any(overlap(b,r[1])>.55 or overlap(r[1],b)>.55 for r in src):
            lines.append([t,b,s])
    return lines

def clipped_lines(fr,items,regions,native_count=0):
    """Find residual strokes touching an already recognized line, outside
    illustrations. This is a retry hint only, never a reason to cover ink."""
    em=fr['base'];w,h=fr['size']
    used={j for b in fr['blocks'] if not b.get('overprint') for j in b['ids'] if j>=native_count}
    choices={}
    for pos,box in enumerate(regions):
        if not (1.3*em<=width(box)<=9*em and .36*em<=height(box)<=1.4*em):continue
        for i in used:
            text,orig,confidence=items[i];x,y,X,Y=orig
            if (len(text)<6 or not re.search(r'[A-Za-z]{3}',text) or confidence<.67
                or not .46*em<=height(orig)<=1.35*em or width(orig)<em*3
                or width(orig)+width(box)>w*.6):continue
            if abs(y+Y-box[1]-box[3])>.62*height(orig):continue
            if not .47<=height(box)/height(orig)<=1.28:continue
            suffix=abs(X-box[0])<=.38*em
            if not suffix and abs(x-box[2])>.38*em:continue
            bounds=clip([min(x,box[0]),min(y,box[1]),max(X,box[2]),max(Y,box[3])],w,h)
            if any(area(inter(bounds,p))>0 for p in fr['photos']):continue
            if any(j!=i and area(inter(r,bounds))>.12*min(area(r),area(bounds))for j,(_,r,_)in enumerate(items)):continue
            choices.setdefault(i,[]).append((pos,bounds,suffix))
    # Ambiguous two-sided fragments stay untouched.
    return [(i,*options[0])for i,options in sorted(choices.items())if len(options)==1][:32]

def unfinished_lines(fr,items,regions,native_count=0):
    """Mark a likely clipped OCR row without guessing text or painting over it.

    Only offer a replacement for a whole single-line box. Replacing one row of
    a larger paragraph would leave the old paragraph behind in the text layer.
    """
    grouped={b['ids'][0]:b for b in fr['blocks'] if len(b['ids'])==1 and len(b['lines'])==1
             and not any(b.get(t)for t in ('retain','manual','overprint','addition'))}
    gaps=[]
    for i,pos,box,suffix in clipped_lines(fr,items,regions,native_count):
        b=grouped.get(i)
        if b is None or any(overlap(box,g['b'])>.2 for g in fr.get('gaps',[])):continue
        if any(overlap(other['b'],box)>.12 for other in fr['blocks']if other is not b):continue
        if overlap(b['b'],box)<.82:continue
        gaps.append(dict(b=box,label='行尾文字'if suffix else'行首文字',block=b['id'],fragment=regions[pos]))
    return gaps

def retry_clipped(ocr,img,fr,items,regions,native_count=0):
    """Re-read the full line, accepting only extensions that reproduce the
    existing text and are supported by the location of the new OCR box."""
    recovered={};consumed=set()
    for i,pos,box,suffix in clipped_lines(fr,items,regions,native_count):
        if pos in consumed:continue
        x,y,X,Y=box
        patch=cv2.resize(img[y:Y,x:X],None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC)
        patch=cv2.copyMakeBorder(patch,32,32,32,32,cv2.BORDER_CONSTANT,value=(255,255,255))
        try:found=lines(ocr,patch)
        except (ValueError,RuntimeError,cv2.error):continue
        if len(found)!=1:continue
        new,r,quality=found[0];prev,old,conf=items[i]
        if (quality<.89 or width(r)<width(box)*2.58 or
            not re.search(r'[a-zA-Z]',new) or len(new)>len(prev)+44):continue
        # Do not accept character substitutions, changed numbers or missing
        # punctuation in the known part, even at a higher confidence score.
        a=''.join(prev.split());b=''.join(new.split())
        if not (b.startswith(a)if suffix else b.endswith(a)):continue
        diff=b[len(a):]if suffix else b[:-len(a)]
        if len(re.findall('[A-Za-z]',diff))<2:continue
        if not .38<=(len(diff)/len(a))/(width(regions[pos])/width(old))<=2.35:continue
        recovered[i]=[new,box,quality];consumed.add(pos)
    return recovered,[r for pos,r in enumerate(regions)if pos not in consumed]

def fix_residue(ocr,img,fr,items,regions):
    """Retry missed lines at 2x. Do not chase protected logos, prices or graphic fragments."""
    h,w=img.shape[:2];em=fr['base'];hits=[]
    for b in regions:
        if width(b)<em*2.45 or height(b)<em*.46 or height(b)>em*3.25:continue
        if any(overlap(b,items[k][1])>.35 for k,reason in fr['preserved']):continue
        if any(overlap(b,r)>.09 for r in fr['photos']):continue
        x,y,X,Y=clip([b[0]-4,b[1]-2,b[2]+4,b[3]+2],w,h)
        crop=cv2.resize(img[y:Y,x:X],None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
        crop=cv2.copyMakeBorder(crop,26,26,26,26,cv2.BORDER_CONSTANT,value=(255,255,255))
        try:rows=lines(ocr,crop)
        except (ValueError,RuntimeError,cv2.error):continue
        for t,r,s in rows:
            if s<.86 or len(re.findall('[a-zA-Z]',t))<3:continue
            a=clip([x+(r[0]-26)/2,y+(r[1]-26)/2,x+(r[2]-26)/2,y+(r[3]-26)/2],w,h)
            if any(overlap(a,z[1])>.26 or overlap(z[1],a)>.55 for z in items+hits):continue
            hits.append([t,a,s])
        if len(hits)>100:break
    return hits
class Reader:
    def __init__(self,work,mode='small'):
        self.work=work;self.mode=mode;self.ld=None;self.ocr=None
    def detector(self):
        if self.ld is None:self.ld=layout_engine()
        return self.ld
    def recognize(self):
        if self.ocr is None:self.ocr=ocr_engine(self.mode)
        return self.ocr
    def page(self,p,no,progress=lambda t:None,stop=lambda:False):
        key=f'{no:03}.json'
        rawpath=self.work/self.mode/key
        laypath=self.work/'layout'/key
        img=pixels(p);h,w=img.shape[:2]
        types=[];native_count=0;method='扫描识别'
        if rawpath.exists() and laypath.exists():
            raw=read(rawpath);items=raw['items'];types=raw.get('types',[]);method=raw.get('method',method);native_count=raw.get('native',0)
        else:
            progress('分析版面')
            text,types,images,v=native(p,img)
            raster=max([area(r)/(w*h) for r in images]+[0])
            need_ocr=not text or v>0 or (raster>.45 and len(text)<24) or (raster>.8 and len(text)>12)
            if laypath.is_file():blocks=read(laypath)['items']
            else:
                blocks=layout(self.detector(),img)
                # Preserve true embedded illustrations, not the page-size scans or charts of type.
                for r in images:
                    if area(r)/(w*h)>.65:continue
                    if any(k in ('text','paragraph_title','doc_title') and inside(b,r) and ((height(b)>h*.036 and width(b)>w*.08) or k=='doc_title') for k,b,s in blocks):continue
                    if not any(k=='image' and overlap(r,b)>.87 for k,b,s in blocks):blocks.append(['image',r,.99])
                store(laypath,{'size':[w,h],'items':blocks})
            if stop():raise InterruptedError()
            if not need_ocr:
                # On mixed documents look for an article-like block that has no native text at all.
                need_ocr=any(k in ('doc_title','text','paragraph_title') and s>.58 and area(a)>w*h*.004 and not any(inside(b,a) for _,b,_ in text) and not any(inside(a,r) for k0,r,_ in blocks if k0=='image') for k,a,s in blocks)
            # Scan substantial embedded panels too. Layout models sometimes call
            # a whole column an image and otherwise leave its prose unread.
            if not need_ocr and any(.065<area(a)/(w*h)<.82 for a in images):
                need_ocr=any(k=='image' and area(a)>w*h*.065 for k,a,_ in blocks)
            if need_ocr:
                progress('识别文字')
                items=lines(self.recognize(),img)
                if text and (raster<.8 or len(text)<24):
                    # On mixed pages prefer the original character data to OCR.
                    # Retain its font weights alongside OCR-only lines.
                    items=merge_scanned(text,items)
                    native_count=len(text)
                    method='混合识别'
                elif not items and text:items=text;method='文字层回退'
                else:types=[]
            else:items=text;method='原生文字';native_count=len(text)
            # Keep raw OCR readable and auditable. Existing approved previews
            # and cached editions must not be silently re-segmented.
            store(rawpath,{'size':[w,h],'items':items,'method':method,'native':native_count,'types':types,
                           'restore_spacing':method in ('扫描识别','混合识别')})
        if stop():raise InterruptedError()
        progress('重建分栏')
        fr=arrange_page(self.work,no,img,self.mode)
        if method!='原生文字' and self.mode=='small' and not (self.work/'rescan'/key).exists():
            from layout import kept_rectangles
            # Avoid needlessly re-recognizing an intentionally kept wordmark,
            # URL or column of serials when looking for missed source text.
            suspect=uncovered(img,dict(fr,preserve_boxes=kept_rectangles(fr,items)))
            # The segmentation model sometimes sees an entire photo credit
            # which the OCR detector completely misses. Retry the full box
            # instead of recognizing individual pieces of the same line.
            for gap in fr.get('gaps',[]):
                a=gap['b']
                if height(a)<=3.25*fr['base']:
                    suspect=[a]+[b for b in suspect if overlap(b,a)<.50 and overlap(a,b)<.50]
            if suspect:
                progress('复查漏行')
                repairs,remaining=retry_clipped(self.recognize(),img,fr,items,suspect,native_count)
                revised=[repairs.get(i,r)for i,r in enumerate(items)]
                extra=fix_residue(self.recognize(),img,fr,revised,remaining)
                if extra or repairs:
                    raw=read(rawpath)
                    if repairs:raw['line_before_retry']={str(i):items[i]for i in repairs}
                    raw['items']=revised+extra;raw['recovered']=len(extra);store(rawpath,raw)
                    fr=arrange_page(self.work,no,img,self.mode)
            store(self.work/'rescan'/key,{'checked':len(suspect)})
        if types and native_count:
            allsizes=[z[0] for z in types]
            base=statistics.median(allsizes)
            for b in fr['blocks']:
                valid=[types[j] for j in b['ids'] if j<len(types)]
                if not valid:continue
                sz=statistics.median([i[0] for i in valid])
                if sz>=base*1.45:b['role']='title'
                if sum(v[1] for v in valid)>len(valid)*.5:b['face']='Strong'
        fr['method']=method;fr['mode']=self.mode
        store(self.work/'frames'/key,fr)
        return fr
