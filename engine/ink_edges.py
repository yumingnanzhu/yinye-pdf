"""Remove small ends of letters clipped by a scan box, without moving the type.

Only strokes crossing from an existing mask onto plain paper qualify.  Do
not extend a mask across an isolated dot, unrecognised word, picture or rule.
"""
from __future__ import annotations
import cv2
import numpy as np
from layout import area, inter

def line_index(frame):
    """Small vertical bins avoid a page-wide search per connected component."""
    bins={}
    for b in frame['blocks']:
        if (any(b.get(k) for k in ('retain','addition','inverse','blend','auto_cell','table_label','overprint'))
                or b.get('role') in ('market','weather')):continue
        for j,line in enumerate(b['lines']):
            x,y,X,Y=line
            if not 8<=Y-y<=95 or X-x<Y-y:continue
            for k in range(y//72,(Y-1)//72+1):bins.setdefault(k,[]).append((b['id'],j,line))
    return bins

def extend(img,gray,frame,mask,protected,rules):
    """Return non-overlapping paint operations and their source-line provenance."""
    # This pass is applied only to scans. Look at printed ink, never at a
    # rendering of the replacement text, and leave native glyphs to PDF redaction.
    h,w=gray.shape
    if w*h>20_000_000 or frame.get('method')=='原生文字' or not np.any(mask):return []
    ink=(gray<173).astype(np.uint8)
    contact=ink & (mask==0) & (protected==0) & (rules==0)
    contact &= cv2.dilate(ink & (mask!=0),np.ones((3,3),np.uint8))
    if not np.any(contact):return []
    bins=line_index(frame)
    if not bins:return []
    _,ids,stats,_=cv2.connectedComponentsWithStats(ink,connectivity=8)
    out=[]
    for idx in np.unique(ids[contact!=0]).tolist():
        x,y,u,v,total=map(int,stats[idx])
        if x<2 or y<2 or x+u+2>w or y+v+2>h or not (2<=u<=96 and 2<=v<=95) or total<6:continue
        X,Y=x+u,y+v
        patch=ids[y:Y,x:X]==idx
        tail=patch & (mask[y:Y,x:X]==0)
        n=int(tail.sum())
        if not 2<=n<=min(64,.51*total) or gray[y:Y,x:X][tail].min()>=135:continue
        if np.any(protected[y:Y,x:X][patch]) or np.any(rules[y:Y,x:X][patch]):continue
        # One tight ink island has to straddle a known edge. Check the full
        # extent, not only the small number of pixels left outside.
        z=[x,y,X,Y]
        found=[]
        for i in range(y//72,(Y-1)//72+1):
            for bid,j,box in bins.get(i,()):
                a,b,c,d=box;em=d-b
                if min(c,X)<=max(a,x) or min(d,Y)<=max(b,y):continue
                if v>1.14*em or u>1.55*em or min(v,u)<.064*em:continue
                if max(a-x,X-c)>min(6,.37*em) or max(b-y,Y-d)>min(4,.23*em):continue
                found.append((area(inter(box,z)),bid,j,box))
        if not found:continue
        _,bid,j,line=max(found)
        ox,oy,r,t=line
        if x>=ox and X<=r and y>=oy and Y<=t:continue
        yy,xx=np.nonzero(tail)
        l=max(0,x+int(xx.min())-1);q=min(w,x+int(xx.max())+2)
        a=max(0,y+int(yy.min())-1);d=min(h,y+int(yy.max())+2)
        if min(q-l,d-a)>6:continue
        if np.any(protected[a:d,l:q]) or np.any(rules[a:d,l:q]):continue
        # No adjacent strokes or colored paper. A narrow neutral shade may
        # surround the letter, e.g. a message bubble. Sample the same line.
        field=img[max(0,a-2):d+2,max(0,l-5):q+5]
        light=field[field.min(axis=2)>178]
        if len(light)<field.shape[0]*field.shape[1]*.4:continue
        val=np.median(light,axis=0)
        if min(val)<196 or max(val)-min(val)>9 or np.quantile(np.abs(light-val),.8)>15:continue
        seg=ids[a:d,l:q]
        if np.any((seg!=0)&(seg!=idx)&(mask[a:d,l:q]==0)):continue
        # Only fill a 1px halo of that component and only pixels still visible.
        roi=mask[a:d,l:q]
        fill=(cv2.dilate((seg==idx).astype(np.uint8),np.ones((3,3),np.uint8))>0)&(roi==0)
        if not fill.any():continue
        bg=(255,255,255) if min(val)>=246 else tuple(map(int,val))
        roi[fill]=255
        out.append((dict(block=bid,line=j,area=[l,a,q,d],ink=n,painted=int(fill.sum())),fill,bg))
    return out
