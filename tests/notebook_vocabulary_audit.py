"""Pinned notebook train vocabulary audit and bounded frozen recognizer test.
No private data, no dataset loader execution, no model training."""
import argparse, collections, hashlib, io, json, math, re, unicodedata, zipfile
from pathlib import Path
from probe_school_notebooks import REVISION, SHA256, VAL_SHA256, SIZE, read_pinned, polygon_status
from notebook_crop_pilot import select, key, member_for, crop_box
from notebook_range_zip import RangeZip, http_fetch
from ink_medium_fusion import verify_model, tensor, edit, MODEL_SHA256, MODEL_REVISION

TRAIN_SHA = '9436135b4fed7ee05e04d4ae32b9edfb46dd75fae7d022726ac23d1bf42aeee6'
TRAIN_SIZE = 154513983
WORD = re.compile(r'[а-яё]+')
PROFILES = ('novel', 'rare', 'common')


def read_train(path):
    if path.stat().st_size != TRAIN_SIZE:raise ValueError('Train metadata size mismatch')
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    if h.hexdigest()!=TRAIN_SHA:raise ValueError('Train metadata hash mismatch')
    with path.open(encoding='utf-8') as f:return json.load(f)


def norm(text):
    return ' '.join(unicodedata.normalize('NFC',text).casefold().split())


def inventory(data):
    images=data.get('images'); anns=data.get('annotations'); cats=data.get('categories')
    if not isinstance(images,list) or not isinstance(anns,list) or not isinstance(cats,list) or len(images)>4000 or len(anns)>1000000:
        raise ValueError('Metadata schema or budget')
    def index(rows):
        out={}
        for x in rows:
            if not isinstance(x,dict) or type(x.get('id')) is not int or x['id'] in out:raise ValueError('Duplicate ID')
            out[x['id']]=x
        return out
    im=index(images); cat=index(cats); names=set(); texts=collections.Counter(); words=collections.Counter(); word_rows=collections.Counter(); pages=set(); n=0
    for m in im.values():
        name=m.get('file_name')
        if not isinstance(name,str) or not name.strip():raise ValueError('Missing file name')
        name=name.replace('\\','/').strip()
        if name in names:raise ValueError('Repeated page name')
        names.add(name)
    for a in anns:
        if type(a.get('image_id')) is not int or a['image_id'] not in im or type(a.get('category_id')) is not int or a['category_id'] not in cat:raise ValueError('Orphan annotation')
        attrs=a.get('attributes')
        text=attrs.get('translation') if isinstance(attrs,dict) else None
        if not isinstance(text,str) or len(text)>20000:continue
        text=norm(text); tokens=WORD.findall(text)
        if not tokens:continue
        n+=1;pages.add(a['image_id']);texts[text]+=1
        # Word counts across all categories can double count nested line/word
        # annotations. Separate category-0 exact single-word occurrences.
        words.update(tokens)
        if a['category_id']==0 and WORD.fullmatch(text):word_rows[text]+=1
    return dict(names=names,texts=texts,words=words,word_rows=word_rows,pages=len(pages),annotations=len(anns),russian_annotations=n)


def summary(inv):
    return dict(pages=len(inv['names']),pages_with_russian=inv['pages'],annotations=inv['annotations'],russian_annotations=inv['russian_annotations'],unique_reference_texts=len(inv['texts']),unique_word_tokens=len(inv['words']),category0_single_word_rows=sum(inv['word_rows'].values()),category0_unique_words=len(inv['word_rows']),category0_hapax=sum(v==1 for v in inv['word_rows'].values()))


def overlap(train,test):
    shared=set(train['texts'])&set(test['texts'])
    novel=set(test['word_rows'])-set(train['words'])
    return dict(shared_file_names=len(train['names']&test['names']),shared_exact_text_types=len(shared),shared_multiword_types=sum(len(t.split())>=2 for t in shared),shared_five_word_types=sum(len(t.split())>=5 for t in shared),novel_single_word_types=len(novel),novel_single_word_rows=sum(test['word_rows'][w] for w in novel),test_single_word_rows=sum(test['word_rows'].values()))


def frequency(word,train):
    if word not in train['words']:return 'novel'
    return 'rare' if train['word_rows'][word]<=3 else 'common'


def choose(data,train,pages=12,per_group=12):
    excluded={m['id'] for m,_ in select(data)}
    images={m['id']:m for m in data['images']}
    grouped=collections.defaultdict(lambda:collections.defaultdict(list))
    for i,a in enumerate(data['annotations']):
        if a['image_id'] in excluded or a['category_id']!=0:continue
        attrs=a.get('attributes');s=attrs.get('translation') if isinstance(attrs,dict) else None
        if not isinstance(s,str):continue
        s=norm(s);m=images[a['image_id']]
        if not WORD.fullmatch(s) or not 2<=len(s)<=24 or polygon_status(a.get('segmentation'),m)!='valid':continue
        grouped[m['id']][frequency(s,train)].append((i,a,s))
    eligible=[p for p,g in grouped.items() if all(g[k] for k in PROFILES)]
    selected=sorted(eligible,key=lambda x:key('novel-v1:'+str(x)))[:pages]
    if len(selected)!=pages:raise ValueError('Insufficient pages with all frequency groups')
    return [(images[p],[(k,a,s) for k in PROFILES for _,a,s in sorted(grouped[p][k],key=lambda x:key('novel-v1:'+str(x[0])))[:per_group]]) for p in selected]


def run(train_path,val_path,test_path,model_path,output):
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
    train=inventory(read_train(train_path))
    val=inventory(read_pinned(val_path,VAL_SHA256))
    test_data=read_pinned(test_path,SHA256,SIZE); test=inventory(test_data)
    if train['names']&val['names'] or train['names']&test['names'] or val['names']&test['names']:raise ValueError('Publisher file name split overlaps')
    selected=choose(test_data,train);verify_model(model_path)
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(model_path),sess_options=opts,providers=['CPUExecutionProvider'])
    if [v.name for v in session.get_inputs()]!=['x'] or [v.name for v in session.get_outputs()]!=['fetch_name_0']:raise ValueError('Unexpected model graph')
    decoder=CTCLabelDecode(character=session.get_modelmeta().custom_metadata_map['character'].splitlines())
    if len(decoder.character)!=852:raise ValueError('Alphabet contract')
    counts={k:collections.Counter() for k in PROFILES}; types={k:set() for k in PROFILES};page_hash=set()
    Image.MAX_IMAGE_PIXELS=30000000
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        for meta,rows in selected:
            raw=archive.read(member_for(meta['file_name'],entries));digest=hashlib.sha256(raw).digest()
            if digest in page_hash:raise ValueError('Duplicate actual selected page image')
            page_hash.add(digest)
            with Image.open(io.BytesIO(raw)) as im:
                if im.size!=(meta['width'],meta['height']) or im.width*im.height>30000000:raise ValueError('Image dimensions mismatch')
                rgb=im.convert('RGB')
                for k,ann,ref in rows:
                    c=counts[k];types[k].add(ref);c['samples']+=1;c['chars']+=len(ref);pred=''
                    try:x=tensor(rgb.crop(crop_box(ann['segmentation'],rgb.width,rgb.height)))
                    except ValueError:c['unsupported']+=1
                    else:
                        z=session.run(None,{'x':x})[0]
                        if z.ndim!=3 or z.shape[0]!=1 or z.shape[2]!=852 or not np.isfinite(z).all():raise ValueError('Model tensor contract')
                        pred=norm(decoder.decode(z.argmax(axis=2),z.max(axis=2),remove_duplicate=True)[0][0][0])
                    c['correct']+=pred==ref;c['edits']+=edit(ref,pred);c['empty']+=not pred
        transport=dict(transferred_bytes=source.used,range_requests=source.requests)
    profiles={}
    for k,c in counts.items():
        if not c['samples'] or c['unsupported']==c['samples']:raise ValueError('Incomplete real inference')
        profiles[k]=dict(c,unique_types=len(types[k]),exact=c['correct']/c['samples'],cer=c['edits']/c['chars'])
    report=dict(scope='Publisher split lexical audit and frozen native-shape Medium crop test, 12 pages excluding prior fixed 12 test pages. Not proof of independent writers or unknown pretraining; no training. Novel means absent from publisher train annotations, not necessarily unseen by frozen model. Unsupported shapes counted as errors.',revision=REVISION,train_sha256=TRAIN_SHA,model_sha256=MODEL_SHA256,model_revision=MODEL_REVISION,train=summary(train),validation=summary(val),test=summary(test),train_validation=overlap(train,val),train_test=overlap(train,test),pages=len(selected),profiles=profiles,**transport)
    output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


def selftest():
    def fixture(n,words):
        return dict(images=[dict(id=i,file_name=f'p{i}.png',width=100,height=100) for i in range(n)],categories=[dict(id=0)],annotations=[dict(image_id=i,category_id=0,segmentation=[1,1,20,1,20,20,1,20],attributes={'translation':w}) for i in range(n) for w in words])
    for n in range(1,201):
        a=inventory(fixture(n,['слово','редко','НОВОЕ СЛОВО']))
        b=inventory(fixture(1,['слово','редко','неизвестно']))
        assert a['word_rows']['слово']==n and a['words']['слово']==2*n
        assert overlap(a,b)['novel_single_word_rows']==1 and frequency('неизвестно',a)=='novel'
        assert frequency('слово',a)==('rare' if n<=3 else 'common')
        assert 'слово' not in json.dumps(summary(a),ensure_ascii=False)
    train=inventory(fixture(10,['слово','редко']));train['word_rows']['редко']=1
    d=fixture(30,['слово','редко','неизвестно'])
    rows=choose(d,train,12,1);prior={m['id'] for m,_ in select(d)}
    assert len(rows)==12 and not prior&{m['id'] for m,_ in rows}
    assert all({k for k,_,_ in a}==set(PROFILES) for _,a in rows)
    try:inventory(dict(d,images=d['images']+[d['images'][0]]))
    except ValueError:pass
    else:raise AssertionError('Accepted duplicate page')
    print('PASS: 200 vocabulary/overlap fixtures, privacy counts, disjoint page selection and malformed metadata guard')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for k in ('train','validation','test','model','output'):p.add_argument('--'+k,type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    elif all((a.train,a.validation,a.test,a.model,a.output)):run(a.train,a.validation,a.test,a.model,a.output)
    else:p.error('Missing pinned input')
