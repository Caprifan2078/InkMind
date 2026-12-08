"""Local-only import of explicitly authorized Xournal++ word annotations.
Input format: gzipped XML .xopp/.xoj and stroke-index ground truth v1.0.0.
No external PDF, images, names, actual timestamps or automatic training.
"""
import argparse
import gzip
import hashlib
import io
import json
import math
import os
import tempfile
import re
import unicodedata
from pathlib import Path
from defusedxml import ElementTree as ET

MAX_COMPRESSED = 8 * 1024 * 1024
MAX_XML = 16 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024
MAX_STROKES = 20000
MAX_POINTS = 500000
CLASSES = {'word','digit','mathematical_expression','arrow','diagram','table','drawing','separator','correction','other'}
TEXT_CLASSES = {'word','digit','mathematical_expression'}


def bounded(path, limit):
    with path.open('rb') as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError('Input size limit')
    return data


def read_document(raw):
    if len(raw)>MAX_COMPRESSED or raw[:2]!=b'\x1f\x8b':
        raise ValueError('Expected bounded gzip Xournal file')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        xml=f.read(MAX_XML+1)
    if len(xml)>MAX_XML:
        raise ValueError('Expanded XML size limit')
    root=ET.fromstring(xml,forbid_dtd=True,forbid_entities=True,forbid_external=True)
    if root.tag!='xournal':raise ValueError('Unexpected root')
    pages=root.findall('page')
    if not 1<=len(pages)<=512:raise ValueError('Page count limit')
    out={}; points=0
    for p,page in enumerate(pages):
        layers=page.findall('layer')
        if len(layers)>128:raise ValueError('Layer count limit')
        for l,layer in enumerate(layers):
            # Count *all* stroke elements, not just pen, to preserve annotation indices.
            for i,stroke in enumerate(layer.findall('stroke')):
                if len(out)>=MAX_STROKES:raise ValueError('Stroke count limit')
                values=(stroke.text or '').split()
                if not values or len(values)%2 or len(values)>200000:raise ValueError('Invalid stroke coordinates')
                coords=list(map(float,values))
                if any(not math.isfinite(x) or abs(x)>1000000 for x in coords):raise ValueError('Invalid coordinate')
                points+=len(coords)//2
                if points>MAX_POINTS:raise ValueError('Point count limit')
                out[p,l,i]=(stroke.get('tool'),list(zip(coords[::2],coords[1::2])))
    if not out:raise ValueError('No strokes')
    return out


def json_unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('Duplicate JSON key')
        out[key]=value
    return out


def convert(raw, truth, writer, language):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',writer) or language not in ('ru','en'):
        raise ValueError('Use an anonymous writer ID and supported language')
    digest=hashlib.sha256(raw).hexdigest()
    if not isinstance(truth,dict) or truth.get('schema_version')!='1.0.0' or not isinstance(truth.get('source_document'),dict) or truth['source_document'].get('sha256')!=digest:
        raise ValueError('Annotation schema or document SHA-256 mismatch')
    annotations=truth.get('annotations')
    if not isinstance(annotations,list) or not 1<=len(annotations)<=MAX_STROKES:
        raise ValueError('Annotation count limit')
    strokes=read_document(raw); used=set(); rows=[]; excluded=0
    alphabet=r'[а-яё]' if language=='ru' else r'[a-z]'
    other_alphabet=r'[a-z]' if language=='ru' else r'[а-яё]'
    for annotation in annotations:
        if not isinstance(annotation,dict):raise ValueError('Invalid annotation')
        cls=annotation.get('class'); p=annotation.get('page_index'); l=annotation.get('layer_index'); idx=annotation.get('stroke_indices')
        if cls not in CLASSES or type(p) is not int or type(l) is not int or not isinstance(idx,list) or not idx or len(idx)>MAX_STROKES or any(type(i) is not int or i<0 for i in idx):
            raise ValueError('Invalid stroke reference')
        keys=[(p,l,i) for i in sorted(idx)]
        if len(set(keys))!=len(keys) or used.intersection(keys) or any(k not in strokes for k in keys):
            raise ValueError('Repeated or missing stroke reference')
        used.update(keys)
        text=annotation.get('text')
        if cls in TEXT_CLASSES and (not isinstance(text,str) or not text.strip() or len(text)>1024):raise ValueError('Invalid transcription')
        if cls not in TEXT_CLASSES and text is not None:raise ValueError('Unexpected transcription')
        if cls!='word' or not re.search(alphabet,text,re.I) or re.search(other_alphabet,text,re.I):
            excluded+=1;continue
        text=unicodedata.normalize('NFC',text.strip())
        if len(text)>256 or any(c.isspace() or unicodedata.category(c).startswith('C') for c in text):raise ValueError('Invalid word label')
        selected=[strokes[k] for k in keys]
        if any(tool!='pen' for tool,_ in selected):raise ValueError('Word includes non-pen stroke')
        coords=[point for _,st in selected for point in st]
        if len(coords)>100000:raise ValueError('Word point limit')
        xs,ys=zip(*coords);xmin,ymin=min(xs),min(ys)
        width,height=max(xs)-xmin+8,max(ys)-ymin+8
        if max(width,height)>1000000:raise ValueError('Word extent limit')
        clock=0; ink=[]
        for _,st in selected:
            line=[]
            for x,y in st:
                line.append([x-xmin+4,y-ymin+4,clock]);clock+=1
            ink.append(line);clock+=1
        identity=hashlib.sha256((digest+':'+','.join(str(k) for k in keys)).encode()).hexdigest()
        rows.append(dict(id='xournal-'+identity,kind='human',language=language,style='unknown',writer_id=writer,text=text,
                         sample_unit='word',source='local-author-authorized-xournal',source_revision=digest,license='explicit-local-use-only',
                         timestamp_source='synthetic_order_only_no_real_time',width=width,height=height,strokes=ink))
    if used!=set(strokes):raise ValueError('Incomplete annotations')
    if not rows:raise ValueError('No supported word annotations')
    return rows,dict(words=len(rows),excluded_annotations=excluded,strokes=len(strokes),timing='order only; not measured')


def write_private(output, rows):
    if output.exists() or output.is_symlink():raise FileExistsError('Refusing to overwrite')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=output.parent,prefix='.inkmind-private-',delete=False) as f:
            temp=Path(f.name)
            for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
            f.flush();os.fsync(f.fileno())
        os.link(temp,output)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)


def selftest():
    import random
    def doc(strokes):return gzip.compress(('<xournal><page><layer>'+''.join(strokes)+'</layer></page></xournal>').encode())
    def stroke(points,tool='pen'):return '<stroke tool="'+tool+'">'+points+'</stroke>'
    def label(indices,text='мама',cls='word'):return dict(class_=cls,page_index=0,layer_index=0,stroke_indices=indices,text=text)
    def annotation(indices,text='мама',cls='word'):
        a=label(indices,text,cls);a['class']=a.pop('class_');return a
    def sidecar(raw,anns):return dict(schema_version='1.0.0',source_document=dict(sha256=hashlib.sha256(raw).hexdigest()),annotations=anns)
    def refuse(fn):
        try:fn()
        except Exception:return
        raise AssertionError('Accepted malformed fixture')
    rng=random.Random(87)
    for _ in range(500):
        x,y=rng.randint(0,200),rng.randint(0,200)
        raw=doc([stroke(f'{x} {y} {x+5} {y+10}'),stroke('20 20 25 25','highlighter'),stroke(f'{x+20} {y+1}')])
        gt=sidecar(raw,[annotation([2,0]),annotation([1],None,'other')]);rows,report=convert(raw,gt,'anonymous','ru')
        assert len(rows)==1 and len(rows[0]['strokes'])==2 and report['strokes']==3
        assert rows[0]['strokes'][0][0]==[4,4,0] and rows[0]['strokes'][1][0]==[24,5,3]
        assert rows[0]['timestamp_source']=='synthetic_order_only_no_real_time'
        refuse(lambda:convert(raw,sidecar(raw,[annotation([0,2])]),'anonymous','ru'))
        refuse(lambda:convert(raw,sidecar(raw,[annotation([0,2]),annotation([0,1],None,'other')]),'anonymous','ru'))
        refuse(lambda:convert(raw,sidecar(raw,[annotation([0,1,2])]),'anonymous','ru'))
        refuse(lambda:convert(raw,sidecar(raw,[annotation([0,0,2]),annotation([1],None,'other')]),'anonymous','ru'))
        refuse(lambda:convert(raw,sidecar(raw,[annotation([0,3]),annotation([1],None,'other')]),'anonymous','ru'))
        refuse(lambda:convert(raw,dict(gt,source_document={'sha256':'0'*64}),'anonymous','ru'))
    for bad in [b'not gzip',gzip.compress(b'<!DOCTYPE xournal [<!ENTITY x "bad">]><xournal>&x;</xournal>'),doc([stroke('nan 0')]),doc([stroke('0 1 2')]),doc([stroke('1000001 0')])]:
        refuse(lambda:read_document(bad))
    refuse(lambda:read_document(gzip.compress(b' '* (MAX_XML+1))))
    refuse(lambda:json.loads('{"a":1,"a":2}',object_pairs_hook=json_unique))
    with tempfile.TemporaryDirectory() as d:
        output=Path(d)/'data.jsonl';write_private(output,rows)
        assert json.loads(output.read_text(encoding='utf-8'))==rows[0]
        if os.name=='posix':assert output.stat().st_mode & 0o077==0
        refuse(lambda:write_private(output,rows))
        assert len(list(Path(d).iterdir()))==1
        missing=Path(d)/'fail.jsonl';refuse(lambda:write_private(missing,[object()]))
        assert not missing.exists() and len(list(Path(d).iterdir()))==1
    print('PASS: 500 valid word imports, 3000 malformed annotation refusals, gzip/XML/coordinate/duplicate JSON and private atomic output guards')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true');p.add_argument('--authorized-local-use',action='store_true');p.add_argument('--human-ink',action='store_true')
    for key in ('document','annotations','output'):p.add_argument('--'+key,type=Path)
    p.add_argument('--writer');p.add_argument('--language',choices=('ru','en'))
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.authorized_local_use or not a.human_ink or not all((a.document,a.annotations,a.output,a.writer,a.language)):p.error('Explicit authorization, human-ink declaration and all local paths required')
        if a.output.is_symlink():p.error('Refusing output symlink')
        output=a.output.parent.resolve()/a.output.name; repo=Path(__file__).resolve().parents[1]
        if output.is_relative_to(repo) or any((parent/'.git').exists() for parent in output.parents):p.error('Keep private samples outside Git repositories')
        raw=bounded(a.document,MAX_COMPRESSED);gt=json.loads(bounded(a.annotations,MAX_JSON).decode('utf-8'),object_pairs_hook=json_unique)
        rows,report=convert(raw,gt,a.writer,a.language)
        write_private(output,rows)
        print(json.dumps(report))
