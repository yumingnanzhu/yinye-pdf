"""Offline image extraction, layout and line recognition. Coordinates are source pixels."""
import os, io, json, time, sys, hashlib, secrets
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'data'
MODELS=next((d for d in [ROOT/'models'/'official_models',Path.home()/'AppData/Local/PDFTR/models/official_models',Path.home()/'.paddlex/official_models'] if (d/'PP-OCRv6_small_rec/inference.pdiparams').exists()),Path.home()/'.paddlex/official_models')
for k,v in dict(PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',PADDLE_PDX_CACHE_HOME=str(CACHE/'pdx'),FLAGS_use_mkldnn='0',OMP_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='4',PADDLE_PDX_DISABLE_DEV_MODEL_WL='True').items(): os.environ[k]=v
import numpy as np, cv2, pymupdf as fitz
cv2.setNumThreads(1)
def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def replace_with_retry(staging,dest):
    # A simultaneous reader may briefly deny FILE_SHARE_DELETE on Windows.
    for i in range(26):
        try:
            staging.replace(dest)
            return
        except PermissionError:
            if i==25:raise
            time.sleep(min(.18,.008*(i+1)))
def store(path,data):
    path=Path(path)
    path.parent.mkdir(exist_ok=True,parents=True)
    w=path.with_suffix('.'+secrets.token_hex(6)+'.part')
    try:
        w.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
        replace_with_retry(w,path)
    finally:w.unlink(missing_ok=True)
def read(path): return json.loads(Path(path).read_text(encoding='utf8'))
def pixels(p):
    imgs=p.get_images()
    if len(imgs)==1 and not p.rotation and not p.get_fonts() and not p.get_contents()==[]:
        loc=p.get_image_rects(imgs[0][0],transform=True)
        if len(loc)==1 and max(map(abs,loc[0][0]-p.rect))<1 and loc[0][1].a>0 and loc[0][1].d>0 and not p.get_drawings():
            raw=p.parent.extract_image(imgs[0][0])
            img=cv2.imdecode(np.frombuffer(raw['image'],np.uint8),1)
            if img is not None and img.shape[0]*img.shape[1]<40000000:return img
    scale=min(2900/p.rect.width,4800/p.rect.height,3.5)
    pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
    return cv2.cvtColor(np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3),cv2.COLOR_RGB2BGR)
def modeldir(name):
    path=MODELS/name
    if not (path/'inference.pdiparams').exists(): raise FileNotFoundError(str(path))
    return str(path)
def layout_engine():
    from paddleocr import LayoutDetection
    name='PP-DocLayoutV3'
    return LayoutDetection(model_name=name,model_dir=modeldir(name),cpu_threads=4,enable_mkldnn=False,device='cpu')
def layout(model,img):
    return [[b['label'],[int(round(float(x))) for x in b['coordinate'][:4]],round(float(b['score']),4)] for r in model.predict(img,threshold=0.32) for b in r['boxes']]
def ocr_engine(size='small'):
    from paddleocr import PaddleOCR
    det,rec=[f'PP-OCRv6_{size}_{suffix}' for suffix in ('det','rec')]
    return PaddleOCR(text_detection_model_name=det,text_recognition_model_name=rec,text_detection_model_dir=modeldir(det),text_recognition_model_dir=modeldir(rec),use_doc_orientation_classify=False,use_doc_unwarping=False,use_textline_orientation=False,enable_mkldnn=False,device='cpu',cpu_threads=5,text_recognition_batch_size=16)
def lines(model,img):
    out=[]
    for r in model.predict(img,text_det_limit_side_len=max(img.shape[:2]),text_det_limit_type='max',text_det_box_thresh=0.5,text_det_unclip_ratio=1.45):
        for t,poly,s in zip(r['rec_texts'],r['rec_polys'],r['rec_scores']):
            p=np.asarray(poly).reshape(-1,2)
            if t.strip():out.append([t.strip(),[int(j) for j in (*p.min(axis=0),*p.max(axis=0))],round(float(s),4)])
    return out
def scan(path,mode,pages=None):
    work=CACHE/digest(path)[:16]
    model=None
    with fitz.open(path) as doc:
        for no in (pages or range(1,len(doc)+1)):
            target=work/mode/f'{no:03}.json'
            if target.exists():continue
            start=time.perf_counter()
            img=pixels(doc[no-1])
            if model is None:model=layout_engine() if mode=='layout' else ocr_engine(mode)
            res=layout(model,img) if mode=='layout' else lines(model,img)
            store(target,{'size':list(img.shape[1::-1]),'items':res})
            print(no,img.shape,len(res),round(time.perf_counter()-start,2),flush=True)
if __name__=='__main__':scan(next(ROOT.glob('*.pdf')),sys.argv[1],list(map(int,sys.argv[2:])))
