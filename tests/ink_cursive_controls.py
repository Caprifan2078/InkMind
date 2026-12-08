"""Original calligraphy exercises and synthetic font controls, never human accuracy."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
from ink_medium_fusion import edit, tensor, verify_model, MODEL_SHA256, MODEL_REVISION

FONT_REVISION='1179807583d55291a13604e30b6affd988d08bb4'
FONTS={
    'Marck Script':('marckscript/MarckScript-Regular.ttf','024294bb007f565dab86593181b4a86aeba56338','a06635f4e388ec16b1a4d2c9f81a8d44c271ec07'),
    'Bad Script':('badscript/BadScript-Regular.ttf','6a2aabeb4b5f7b2d6885fb8b39241c310e383528','743f23da9797990a1ea749f1a48db5f1214f7321'),
    'Caveat':('caveat/Caveat[wght].ttf','f84acf2ce2d1b3329b194749530dbaec047e6df6','6e5220c9576d98dfc684e550ddf0d87f68b3edc5'),
}
ALPHABET='абвгдеёжзийклмнопрстуфхцчшщъыьэюя'
LESSONS={
    'alphabet':tuple(' '.join(c.upper()+c for c in ALPHABET[i:i+4]) for i in range(0,len(ALPHABET),4)),
    'similar_shapes':('минимум','тишина','шишки','лилия','миллион','пиши','щука','чаша','чистый лист','петля','ширина','рутина'),
    'joins':('вьюга','подъём','съезд','объём','семья','ручей','письмо','встреча','жужжание','счастье','ёлочный','щёлочь','вверх'),
    'lecture':('новая задача','проверка расчёта','площадь фигуры','связь величин','данные опыта','вывод по теме','среднее значение','учёт расходов','причина ошибки','график функции'),
    'numbers_punctuation':('0123456789','число 150','дата 12.08','А = 2 + 3','темп 25%','итог: 42','пункт 5.','Ответ? Да!'),
}
# All prompts authored for this project; no source benchmark answer is imported.


def git_blob(path):
    raw=path.read_bytes()
    return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()


def load_fonts(root):
    from fontTools.ttLib import TTFont
    result={}
    for name,(relative,blob,license_blob) in FONTS.items():
        path=root/'ofl'/relative; license_path=path.parent/'OFL.txt'
        if git_blob(path)!=blob or git_blob(license_path)!=license_blob or 'SIL OPEN FONT LICENSE' not in license_path.read_text(encoding='utf-8').upper():
            raise ValueError('Font or license provenance mismatch')
        with TTFont(path,lazy=True) as font:
            cmap=set(font.getBestCmap())
        if any(ord(c) not in cmap for c in ALPHABET+ALPHABET.upper()):raise ValueError('Missing Cyrillic alphabet')
        result[name]=(path,cmap)
    return result


def render(text,path,profile):
    from PIL import Image,ImageDraw,ImageFont
    if profile not in ('clear','faded_tilt'):raise ValueError('Unknown profile')
    font=ImageFont.truetype(str(path),48)
    bounds=font.getbbox(text)
    w,h=bounds[2]-bounds[0],bounds[3]-bounds[1]
    if not 0<w<=1500 or not 0<h<=150:raise ValueError('Glyph size')
    margin=12
    im=Image.new('RGB',(w+2*margin,h+2*margin),'white')
    fill=(0,0,0) if profile=='clear' else (100,100,100)
    ImageDraw.Draw(im).text((margin-bounds[0],margin-bounds[1]),text,font=font,fill=fill)
    if profile=='faded_tilt':im=im.rotate(3,resample=Image.Resampling.BICUBIC,expand=True,fillcolor='white')
    return im


def run(root,model,output):
    import numpy as np
    import onnxruntime as ort
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
    verify_model(model); fonts=load_fonts(root)
    options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
    decoder=CTCLabelDecode(character=session.get_modelmeta().custom_metadata_map['character'].splitlines())
    if len(decoder.character)!=852 or [x.name for x in session.get_inputs()]!=['x'] or [x.name for x in session.get_outputs()]!=['fetch_name_0']:raise ValueError('Graph contract')
    results=[]
    for name,(font,cmap) in fonts.items():
        for profile in ('clear','faded_tilt'):
            for group,prompts in LESSONS.items():
                c=collections.Counter(samples=len(prompts),correct=0,chars=0,edits=0,unsupported=0,empty=0)
                for text in prompts:
                    c['chars']+=len(text); pred=''
                    if any(ord(ch) not in cmap for ch in text):c['unsupported']+=1
                    else:
                        im=render(text,font,profile)
                        try:x=tensor(im)
                        except ValueError:c['unsupported']+=1
                        else:
                            scores=session.run(None,{'x':x})[0]
                            if scores.ndim!=3 or scores.shape[0]!=1 or scores.shape[2]!=852 or not np.isfinite(scores).all():raise ValueError('Tensor contract')
                            pred=decoder.decode(scores.argmax(axis=2),scores.max(axis=2),remove_duplicate=True)[0][0][0]
                    c['correct']+=pred==text;c['edits']+=edit(text,pred);c['empty']+=not pred
                results.append(dict(font=name,profile=profile,lesson=group,**c,raw_cer=c['edits']/c['chars'],exact=c['correct']/c['samples']))
    report=dict(scope='Synthetic typeset handwriting-style controls only; no human handwriting, pen trajectories, training or promotion. Raw case-sensitive CER includes unsupported cases.',font_revision=FONT_REVISION,font_license='SIL OFL 1.1',model_revision=MODEL_REVISION,model_sha256=MODEL_SHA256,prompts=sum(map(len,LESSONS.values())),results=results)
    output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


def selftest(font):
    import numpy as np
    from PIL import ImageChops
    all_prompts=[t for prompts in LESSONS.values() for t in prompts]
    assert len(set(all_prompts))==len(all_prompts) and len(all_prompts)>=50
    assert set(ALPHABET+ALPHABET.upper())<=set(''.join(all_prompts))
    assert set('0123456789')<=set(''.join(all_prompts))
    for text in all_prompts:
        for profile in ('clear','faded_tilt'):
            im=render(text,font,profile)
            assert ImageChops.invert(im).getbbox() and im.width<=1600 and im.height<=300
            try:x=tensor(im)
            except ValueError:continue # unsupported native shape remains in the real report denominator
            assert x.shape[2]==48 and x.shape[3]%8==0 and np.isfinite(x).all() and -1<=x.min()<=x.max()<=1
    print(f'PASS: {len(all_prompts)} original prompts, all 66 Cyrillic letter forms, 10 digits, {2*len(all_prompts)} local render controls (system test font only)')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',type=Path)
    for k in ('fonts','model','output'):p.add_argument('--'+k,type=Path)
    a=p.parse_args()
    if a.selftest:selftest(a.selftest)
    elif all((a.fonts,a.model,a.output)):run(a.fonts,a.model,a.output)
    else:p.error('Missing input paths')
