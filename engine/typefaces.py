"""Instantiate the two variable Windows Noto SC families locally. No web font or download."""
from pathlib import Path
import os
DEST=Path(__file__).resolve().parents[1]/'runtime'/'fonts'
FACES={'Song':('Serif',460),'Strong':('Serif',830),'Hei':('Sans',680),'Sans':('Sans',435)}
def prepare():
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    DEST.mkdir(exist_ok=True,parents=True)
    for name,(family,weight) in FACES.items():
        path=DEST/(name+'.ttf')
        if path.is_file():continue
        filename=f'Noto{family}SC-VF.ttf'
        source=DEST/filename
        if not source.is_file():
            source=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/filename
        if not source.is_file():
            raise FileNotFoundError(f'Place {filename} in {DEST} or install the variable font in Windows.')
        print(source,weight,flush=True)
        f=TTFont(source,recalcTimestamp=False)
        instantiateVariableFont(f,{'wght':weight},inplace=True,optimize=False)
        f['OS/2'].usWeightClass=weight
        for i,n in [(1,'YinYe '+name),(2,'Regular'),(4,'YinYe '+name),(6,'YinYe-'+name),(16,'YinYe '+name),(17,'Regular')]:
            for old in list(f['name'].names):
                if old.nameID==i:f['name'].setName(n,i,old.platformID,old.platEncID,old.langID)
        tmp=path.with_suffix('.build')
        f.save(tmp)
        tmp.replace(path)
        f.close()
if __name__=='__main__':prepare()
