"""Create a mask for print, keep original JPEG streams and exclude all illustration pixels."""
from __future__ import annotations
import re
import cv2, numpy as np
from layout import clip,width,height,overlap,inside,mx,my
from scan import fitz

def region(img,b):
    x,y,X,Y=b;return img[y:Y,x:X]
def rectangle(img,b,color):
    x,y,X,Y=b;img[y:Y,x:X]=color
def proof_margin(mask,photo,frame,block):
    """Limit explicit proof corrections to a line of pixels along chart padding.

    The reviewed photo interior is always immutable, as are retained OCR
    numbers. A wider change must be handled as a separate layout decision.
    """
    if not block.get('reviewed') or block.get('overprint') or not block.get('proof_edges'):return
    h,w=mask.shape
    for edge in block['proof_edges']:
        x,y,X,Y=edge
        if not (0<=x<X<=w and 0<=y<Y<=h and Y-y==1 and X-x<=12):continue
        if not region(mask,edge).all() or not region(photo,edge).any():continue
        def touches(r):return min(X,r[2])>max(x,r[0]) and min(Y,r[3])>max(y,r[1])
        if not any(x>=l and X<=r and y>=a-1 and Y<=d+1 for l,a,r,d in block['lines']):continue
        if any(touches(r)for r in frame.get('preserve_boxes',())):continue
        if any(touches(r)for obj in frame['blocks']if obj.get('retain') for r in obj['lines']):continue
        if any(touches([a+2,b+2,c-2,d-2])for a,b,c,d in frame['photos']):continue
        rectangle(photo,edge,0)
def bars(gray,em):
    ink=(gray<178).astype(np.uint8)
    ln=max(28,int(em*3))
    h=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,ln),np.uint8))
    v=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((ln+8,1),np.uint8))
    # Only thin, long rules. A broad headline must not turn into a rule.
    h-=cv2.morphologyEx(h,cv2.MORPH_OPEN,np.ones((max(4,int(.24*em)),1),np.uint8))
    v-=cv2.morphologyEx(v,cv2.MORPH_OPEN,np.ones((1,max(4,int(.24*em))),np.uint8))
    return cv2.dilate(h|v,np.ones((3,3),np.uint8))
def vector_base(page,p,frame):
    """Copy the original drawing operations. Avoid the extra rasterization of embedded photos."""
    if p.rotation or p.first_annot or p.first_widget or not p.get_contents():return False
    if not p.get_fonts():
        page.show_pdf_page(page.rect,p.parent,p.number,keep_proportion=False)
        return True
    # Avoid creating a second searchable layer below the Chinese. Remove text only
    # on a temporary copy. Existing art and every image object are left intact.
    with fitz.open() as tmp:
        tmp.insert_pdf(p.parent,from_page=p.number,to_page=p.number,links=False,annots=False,widgets=False)
        base=tmp[0]
        w,h=frame['size'];sx,sy=base.rect.width/w,base.rect.height/h
        edited=0
        for b in frame['blocks']:
            if b.get('retain') or b.get('addition'):continue
            for x,y,X,Y in b['lines']:
                inset=min((Y-y)*.19,8)
                base.add_redact_annot(fitz.Rect((x+.3)*sx,(y+inset)*sy,(X-.3)*sx,(Y-inset)*sy),fill=False,cross_out=False)
                edited+=1
        if edited:
            base.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,graphics=fitz.PDF_REDACT_LINE_ART_NONE,text=fitz.PDF_REDACT_TEXT_REMOVE)
        if re.search(rb'[A-Za-z]null\s',base.read_contents()):return False
        if re.search('[\u3400-\u9fff]',base.get_text()):return False
        if base.get_contents():page.show_pdf_page(page.rect,tmp,0,keep_proportion=False)
    return True
def source_page(dest,p,img,frame=None):
    # Do not re-encode an unrotated, image-only scan. Native pages get a visual base
    # without a second, hidden, selectable English layer.
    page=dest.new_page(width=p.rect.width,height=p.rect.height)
    images=p.get_images()
    raw=None
    if len(images)==1 and not p.rotation and not p.get_fonts() and images[0][1]==0 and images[0][5]=='DeviceRGB' and images[0][8]=='DCTDecode' and tuple(images[0][2:4])==img.shape[1::-1]:
        loc=p.get_image_rects(images[0][0],transform=True)
        if len(loc)==1 and max(map(abs,loc[0][0]-p.rect))<1 and loc[0][1].a>0 and loc[0][1].d>0 and not p.get_drawings():
            raw=p.parent.extract_image(images[0][0])['image']
    if raw is not None and frame is not None:frame['base_method']='原始 JPEG'
    if raw is None and frame is not None:
        try:
            if vector_base(page,p,frame):
                frame['base_method']='原版图文对象'
                return page
        except (RuntimeError,ValueError,TypeError,fitz.FileDataError):
            # Nonstandard fonts, forms or page contents can defeat PDF rewriting.
            # Discard any partial Form before reverting to a visual page base.
            dest.delete_page(-1)
            page=dest.new_page(width=p.rect.width,height=p.rect.height)
    if raw is None:
        if frame is not None:frame['base_method']='无损格式底图'
        raw=cv2.imencode('.png',img,[cv2.IMWRITE_PNG_COMPRESSION,3])[1].tobytes()
    page.insert_image(page.rect,stream=raw,keep_proportion=False)
    return page
def background(img,b,em):
    x,y,X,Y=b
    roi=img[y:Y,x:X]
    if roi.size==0:return (255,255,255)
    step=max(1,(X-x)//140)
    sample=roi[:,::step].reshape(-1,3)
    # Choose a mode in colour space. A luminance percentile turns blue panels
    # with bold white titles into white rectangles.
    m=np.median(sample,axis=0)
    if m.min()>247:return (255,255,255)
    if m.max()-int(m.min())>29 or m.mean()<180:
        cells=(sample.astype(np.int32)+5)//12
        code=cells[:,0]*484+cells[:,1]*22+cells[:,2]
        key=np.bincount(code).argmax()
        mode=np.median(sample[code==key],axis=0)
        if mode.min()>246:return (255,255,255)
        return tuple(map(int,mode))
    brightness=sample.mean(axis=1)
    val=np.quantile(brightness,.24 if m.mean()<121 else .78)
    core=sample[abs(brightness-val)<7]
    if not len(core):core=sample
    return tuple(map(int,np.median(core,axis=0)))
def smooth_backdrop(img,box):
    """Estimate a two-dimensional flat/gradient ground while rejecting lettering and its shadow."""
    x,y,X,Y=box;h,w=img.shape[:2]
    l,t,r,d=clip([x-30,y-24,X+30,Y+24],w,h)
    a=img[t:d,l:r]
    sample=a[::3,::3].reshape(-1,3).astype(np.float32)
    buckets=sample.astype(np.int32)//16
    code=buckets[:,0]*256+buckets[:,1]*16+buckets[:,2]
    mode=np.bincount(code).argmax()
    center=np.median(sample[code==mode],axis=0)
    grid=a.astype(np.float32)
    good=(np.abs(grid-center).max(axis=2)<45)
    # On a bright saturated field the strongest channel is almost constant.
    # Faint grey shadows are otherwise easily mistaken for part of the gradient.
    if center.max()>184 and center.max()-center.min()>60:
        top=int(np.argmax(center))
        good&=grid[:,:,top]>center[top]-7
    if center.max()<70:good&=grid.max(axis=2)<center.max()+8
    wt=good.astype(np.float32)
    avg=grid*wt[:,:,None]
    fill=np.broadcast_to(center,grid.shape).copy()
    for z in (155,81,41):
        denom=cv2.blur(wt,(z,z))
        num=cv2.blur(avg,(z,z))
        valid=denom>.04
        fill[valid]=num[valid]/denom[valid,None]
    fill=cv2.GaussianBlur(fill,(0,0),4)
    return np.clip(np.rint(fill[y-t:Y-t,x-l:X-l]),0,255).astype(np.uint8)
def align_edges(img,frame):
    """Allow a line of print to meet a picture or the first row of a table.

    Detection often puts the last 3–6 pixels of a photo credit inside the
    photo. Require a real paper gap between the two and trace the nearest
    edge of the line there. Never expand the OCR box into the picture.
    """
    if frame.get('edges_checked'):return
    frame['edges_checked']=True
    height_px,width_px=img.shape[:2]
    photos=frame['photos'];kept=frame.get('preserve_boxes',[])
    if not photos and not kept:return
    # Trim a kept URL's left margin to a clear inter-word gap. Its OCR
    # rectangle sometimes touches the last letter of the preceding label.
    for box in kept:
        l,t,r,d=box;em=d-t
        if em<8 or r-l<4*em:continue
        for b in frame['blocks']:
            if b.get('reviewed')or b.get('retain')or len(b['lines'])!=1:continue
            x,y,X,Y=b['lines'][0]
            if (not l<X<l+.65*em or abs(y-t)>.17*em or abs(d-Y)>.2*em or x>=l-2*em):continue
            crop=img[t:d,l:min(r,l+int(em)),:]
            columns=(crop.min(axis=2)<205).sum(axis=0)
            blank=np.flatnonzero(columns==0)
            if len(blank)<3 or not np.any(columns[:max(1,X-l)]>2):continue
            gaps=np.split(blank,np.flatnonzero(np.diff(blank)>1)+1)
            nearest=min(gaps,key=lambda a:abs(np.median(a)-(X-l)/2))
            if len(nearest)<3 or not np.any(columns[nearest[-1]+1:]>=2):continue
            boundary=l+int(np.median(nearest))
            if l<boundary<=X:
                box[0]=boundary;b['lines']=[[x,y,boundary,Y]]
                b['b']=[b['b'][0],b['b'][1],min(boundary,b['b'][2]),b['b'][3]]
    for b in frame['blocks']:
        if b.get('reviewed') or b.get('retain') or b['role']!='title' or len(b['lines'])!=1:continue
        x,y,X,Y=b['b']
        for l,t,r,d in kept:
            if (x<=l<r<=X and y+.71*(Y-y)<t<Y and d-t<.3*(Y-y) and
               any(q['role']=='rubric' and abs(q['b'][1]-t)<.28*(d-t) and abs(l-q['b'][2])<d-t
                   for q in frame['blocks'])):
                b['b']=[x,y,X,t-2];break
    for b in frame['blocks']:
        if (b.get('overprint') or b.get('reviewed') or b.get('retain') or b.get('addition')
            or len(b['lines'])>4 or b['em']>.021*width_px):continue
        rows=[];hits=0;unsafe=False
        for line in b['lines']:
            x,y,X,Y=line;span=Y-y
            if span<7:unsafe=True;break
            above=below=0
            for l,t,r,d in photos+kept:
                if min(X,r)-max(x,l)<min(X-x,r-l)*.27 or min(d,Y)<=max(y,t):continue
                if y<d<=y+.5*span:above=max(above,d-y)
                elif Y-.5*span<=t<Y:below=max(below,Y-t)
                else:unsafe=True;break
            if unsafe:break
            if not (above or below):rows.append(line);continue
            grey=cv2.cvtColor(img[y:Y,x:X],cv2.COLOR_BGR2GRAY)
            if grey.size<95 or (grey>222).mean()<.38:unsafe=True;break
            ink=(grey<190).mean(axis=1)
            paper=(grey>=222).mean(axis=1)>.91
            half=int(span*.46)
            def boundary(pad,reverse):
                if not pad:return 0
                blank=paper[::-1]if reverse else paper
                density=ink[::-1]if reverse else ink
                # The protected rectangle never touched the printed strokes.
                if not np.any(density[:pad]>.028):return 0
                choices=[i for i in range(min(half,pad+2)) if blank[i] and density[i]<.027]
                if not choices:
                    # A descender can occupy the last row of a table label.
                    # The one-pixel outside pad must itself be blank paper.
                    edge=Y if reverse else y-1
                    if (0<=edge<height_px and density[0]<.09 and blank[0] and
                            (img[edge,x:X].min(axis=1)>222).mean()>.97):
                        return -1
                    return None
                cut=choices[-1]
                if cut+1>=half+1 or max(density[cut+1:span-half+1],default=0)<.055:return None
                return cut+1
            start=boundary(above,False);end=boundary(below,True)
            if start is None or end is None or start+end>span*.53:unsafe=True;break
            if start or end:
                hits+=1
                # Mask padding is one paper pixel above and below. For mixed
                # panels avoid revealing any other overlapping image.
                rows.append([x,y+max(0,start),X,Y-max(0,end)])
            else:rows.append(line)
        if not hits or unsafe:continue
        b['edge_source']=b['lines'];b['lines']=rows
        b['overprint']=True
        l,t,r,d=b['b']
        b['b']=[l,max(t,rows[0][1]),r,min(d,rows[-1][3])]

def change_mask(img,frame,debug=False):
    h,w=img.shape[:2];em=frame['base']
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    mask=np.zeros((h,w),np.uint8)
    protected=np.zeros_like(mask)
    for a in frame['photos']:rectangle(protected,clip(a,w,h),255)
    for a in frame.get('preserve_boxes',[]):rectangle(protected,clip(a,w,h),255)
    blocks=frame['blocks']
    colors=[];blends=[]
    for b in blocks:
        if b.get('retain'):
            for a in b['lines']:rectangle(protected,a,255)
            continue
        if b.get('addition'):continue
        dark=[]
        for line in b['lines']:
            x,y,X,Y=line
            pad=max(1,min(4,round(height(line)*.105)))
            # Cells use measured paper gaps. Padding would erase adjacent numbers.
            box=clip(line if b.get('auto_cell') else [x-pad,y-1,X+pad,Y+1],w,h)
            col=background(img,line,em)
            reverse=sum(col)<375
            if min(col)<215 and max(col)-min(col)>35:
                roi=gray[y:Y,x:X];value=.114*col[0]+.587*col[1]+.299*col[2]
                reverse=(roi>min(230,value+55)).sum()>(roi<max(35,value-55)).sum()*1.5
            dark.append(reverse)
            if b.get('overprint'):rectangle(protected,box,0)
            rectangle(mask,box,255)
            if b.get('blend'):blends.append((box,b.get('blend')))
            elif min(col)<247:colors.append((box,col))
        if frame.get('finish_ink') and b.get('proof_edges'):proof_margin(mask,protected,frame,b)
        if 'inverse' not in b:b['inverse']=bool(sum(dark)>len(dark)/2)
    rules=bars(gray,em)
    # A long crossbar or a serif in oversized print can resemble a page rule.
    # Keep rules crossing a boundary, remove enclosed fragments of the old glyphs.
    for b in blocks:
        if b.get('retain'):continue
        if b.get('drop') and frame.get('finish_ink') and b.get('lines'):
            # A tiny serif on a dropped capital can look like the very end
            # of a rule after morphology. Only discard isolated marks
            # enclosed in the letter's box, never a crossing horizontal line.
            x,y,X,Y=b['b']
            top=max(0,y-3)
            tile=rules[top:Y,x:min(X,x+round(em*3))]
            if tile.size and tile.any():
                _,cc,rects,_=cv2.connectedComponentsWithStats(tile)
                for k,(l,t,u,v,_) in enumerate(rects[1:],1):
                    if (l>1 and t>0 and t+top>=y and l+u<tile.shape[1]-1 and t+v<tile.shape[0]-1
                            and u<em*.55 and v<em*.55):
                        tile[cc==k]=0
        for x,y,X,Y in b['lines']:
            # Frozen plans may still contain a year tile and the text in a
            # single heading. Never leave a fraction of its dark cross-bar.
            if b.get('role') in ('sub','title','rubric') and re.fullmatch(r'(?:19|20)\d{2}[A-Z][a-zA-Z ]{3,36}',b.get('src','')):
                z=rules[y:Y,x:X]
                n,labels,stats,_=cv2.connectedComponentsWithStats(z)
                for k,(l,t,u,v,count) in enumerate(stats[1:],1):
                    if l and t and l+u<X-x and t+v<Y-y:z[labels==k]=0
            if b.get('inverse'):
                rules[max(y-1,0):min(Y+1,h),max(x-3,0):min(w,X+3)]=0
                continue
            if Y-y<em*1.52:continue
            zone=rules[y:Y,x:X]
            if not zone.any():continue
            count,ids,stats,_=cv2.connectedComponentsWithStats(zone)
            for k,(u,v,W,H,N) in enumerate(stats[1:],1):
                if (0<u and u+W<X-x and 0<v and v+H<Y-y) or (W<.4*(X-x) and H<.65*(Y-y) and v>4 and v+H<Y-y-4):zone[ids==k]=0
    mask[(protected>0)|(rules>0)]=0
    tails=[]
    if frame.get('finish_ink'):
        from ink_edges import extend
        tails=extend(img,gray,frame,mask,protected,rules)
        frame['ink_edges']=[hint for hint,_,_ in tails]
    alt=np.zeros((h,w,4),np.uint8)
    alt[:,:,:3]=255
    alt[:,:,3]=mask
    for box,color in colors:
        patch=region(alt,box)
        patch[patch[:,:,3]>0,:3]=color
    for hint,fill,col in tails:
        patch=region(alt,hint['area'])
        patch[fill,:3]=col
    for (x,y,X,Y),style in blends:
        # Recover the gentle colour change of a poster from its background.
        # Sample both ends of each scanline, rejecting the bright reverse type.
        roi=img[y:Y,x:X]
        if not roi.size:continue
        if style=='ink':
            area0=clip([x-8,y-8,X+8,Y+8],w,h)
            source=region(img,area0)
            ink=np.zeros(source.shape[:2],np.uint8)
            a,c=x-area0[0],y-area0[1]
            ink[c:c+Y-y,a:a+X-x]=(roi.min(axis=2)>157).astype(np.uint8)*255
            ink=cv2.dilate(ink,np.ones((5,5),np.uint8))
            fill=cv2.inpaint(source,ink,4,cv2.INPAINT_TELEA)
            fill=fill[c:c+Y-y,a:a+X-x];ink=ink[c:c+Y-y,a:a+X-x]
            patch=alt[y:Y,x:X]
            patch[:,:,:3]=fill
            patch[:,:,3]=ink
            patch[protected[y:Y,x:X]>0,3]=0
            continue
        patch=alt[y:Y,x:X]
        patch[:,:,:3]=smooth_backdrop(img,(x,y,X,Y))
        patch[:,:,3]=255
        patch[protected[y:Y,x:X]>0,3]=0
    if colors or blends:
        # Include a colour bleed in transparent pixels so that PDF viewers which
        # interpolate unassociated RGB samples cannot leave a pale hairline.
        for x,y,X,Y in [q[0] for q in colors+blends]:
            box=clip([x-3,y-3,X+3,Y+3],w,h)
            patch=region(alt,box)
            edge=patch[:,:,3]==0
            patch[edge,:3]=region(img,box)[edge]
    if debug:return alt,protected,rules
    return alt
def erase(page,img,frame,inspect=None):
    if inspect is not None:
        layers=change_mask(img,frame,True)
        updated=inspect(uncovered(img,frame,layers))
        if not updated:layer=layers[0]
        del layers
        if updated:layer=change_mask(img,frame)
    else:layer=change_mask(img,frame)
    if not np.any(layer[:,:,3]):return
    # Lossless transparent overlay is small on a full page of text. Cropping helps
    # covers and illustrated spreads that only have a running header to replace.
    x,y,w,h=cv2.boundingRect(layer[:,:,3].copy())
    sx=page.rect.width/img.shape[1];sy=page.rect.height/img.shape[0]
    alpha=layer[y:y+h,x:x+w,3]
    rgb=layer[y:y+h,x:x+w,:3]
    if np.all(rgb[:,:,0]==rgb[:,:,1]) and np.all(rgb[:,:,0]==rgb[:,:,2]):
        rgb=rgb[:,:,0]
    # Do not let a deduplicated all-white image share the opacity map of another
    # page. Consecutive pages of the same template often have identical extents.
    doc=page.parent
    sm=doc.get_new_xref()
    doc.update_object(sm,f'<< /Type /XObject /Subtype /Image /ColorSpace /DeviceGray /Width {w} /Height {h} /BitsPerComponent 8 >>')
    doc.update_stream(sm,alpha.tobytes())
    ref=doc.get_new_xref()
    colorspace='DeviceGray' if rgb.ndim==2 else 'DeviceRGB'
    doc.update_object(ref,f'<< /Type /XObject /Subtype /Image /ColorSpace /{colorspace} /Width {w} /Height {h} /BitsPerComponent 8 /SMask {sm} 0 R >>')
    doc.update_stream(ref,(rgb if rgb.ndim==2 else rgb[:,:,::-1]).tobytes())
    page.insert_image(fitz.Rect(x*sx,y*sy,(x+w)*sx,(y+h)*sy),xref=ref,keep_proportion=False)
def uncovered(img,frame,layers=None):
    """Find printed strokes still visible outside known text and protected pictures."""
    overlay,protected,rules=layers if layers is not None else change_mask(img,frame,True)
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    ink=(gray<150).astype(np.uint8)
    h,w=ink.shape;em=frame['base']
    ink[(overlay[:,:,3]>0)|(protected>0)|(rules>0)]=0
    # Remove single-pixel scan noise, join nearby glyphs only within one line.
    merged=cv2.dilate(ink,np.ones((3,max(3,int(.54*em))),np.uint8))
    count,_,stats,_=cv2.connectedComponentsWithStats(merged,connectivity=8)
    out=[]
    for x,y,W,H,S in stats[1:].tolist():
        if W<em*1.35 or H<em*.36 or H>em*5 or S<em**2*.35:continue
        b=[x,y,x+W,y+H]
        if region(ink,b).sum()<em**2*.09:continue
        out.append(b)
    return out
