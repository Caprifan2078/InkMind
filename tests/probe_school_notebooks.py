"""Metadata-only audit of a pinned public Russian notebook test set."""
import argparse
import collections
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path

REVISION = 'a10cd26104f054dc116a9dbc4a29c34b494eb9ae'
SHA256 = '5f79f099af410328ce563a424faac3c69170fcd42f89d9d0c65f02a3ffc46018'
SIZE = 14388781
URL = f'https://huggingface.co/datasets/ai-forever/school_notebooks_RU/resolve/{REVISION}/annotations_test.json'


def polygon_status(segmentation, image):
    """Check finite, nondegenerate polygon coordinates; never return geometry."""
    if segmentation is None:
        return 'missing'
    if not isinstance(segmentation, list) or not segmentation:
        return 'invalid'
    polygons = segmentation if isinstance(segmentation[0], list) else [segmentation]
    width, height = image.get('width'), image.get('height')
    def number(x):
        return type(x) in (int, float) and abs(x) <= 1e9 and math.isfinite(x)
    dimensions_known = number(width) and number(height) and width > 0 and height > 0
    outside = False
    for polygon in polygons:
        if not isinstance(polygon, list) or len(polygon) < 6 or len(polygon) % 2 or not all(number(x) for x in polygon):
            return 'invalid'
        points = list(zip(polygon[::2], polygon[1::2]))
        area = abs(sum(x*y2-x2*y for (x,y),(x2,y2) in zip(points, points[1:]+points[:1])))
        if len(set(points)) < 3 or area <= 0:
            return 'degenerate'
        outside |= any(x < 0 or y < 0 or (dimensions_known and (x > width or y > height)) for x,y in points)
    return 'outside' if outside else 'valid' if dimensions_known else 'valid_dimensions_unknown'


def audit(data):
    if not isinstance(data, dict):
        raise ValueError('Expected COCO object')
    images, anns, cats = (data.get(k) for k in ('images', 'annotations', 'categories'))
    if not all(isinstance(v, list) for v in (images, anns, cats)):
        raise ValueError('Missing COCO lists')
    def index(rows):
        out = {}
        for row in rows:
            if not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] in out:
                raise ValueError('Invalid or duplicate ID')
            out[row['id']] = row
        return out
    image_ids, cat_ids = index(images), index(cats)
    pages = collections.defaultdict(list)
    stats = collections.Counter()
    geometry = collections.Counter()
    category_counts = collections.defaultdict(collections.Counter)
    # The publisher requires image_id and category_id, not a polygon id.
    # Preserve every annotation row; never silently collapse duplicate IDs.
    seen_ann_ids = set()
    for ann in anns:
        if not isinstance(ann, dict):
            raise ValueError('Invalid annotation object')
        ident = ann.get('id')
        if ident is None:
            stats['missing_annotation_id'] += 1
        elif type(ident) not in (int, str) or ident == '':
            stats['invalid_annotation_id'] += 1
        else:
            if ident in seen_ann_ids:
                stats['repeated_annotation_id'] += 1
            seen_ann_ids.add(ident)
        if type(ann.get('image_id')) is not int or ann['image_id'] not in image_ids or type(ann.get('category_id')) is not int or ann['category_id'] not in cat_ids:
            raise ValueError('Orphan annotation')
        attrs = ann.get('attributes')
        translation = attrs.get('translation') if isinstance(attrs, dict) else None
        if not isinstance(translation, str):
            stats['missing_or_nonstring_translation'] += 1
            continue
        text = ' '.join(unicodedata.normalize('NFC', translation).casefold().split())
        if not text:
            stats['empty_translation'] += 1
            continue
        if not re.search(r'[а-яё]', text):
            stats['without_russian_letters'] += 1
            continue
        shape = polygon_status(ann.get('segmentation'), image_ids[ann['image_id']])
        geometry[shape] += 1
        category_counts[ann['category_id']][shape] += 1
        pages[ann['image_id']].append(text)
        stats['russian_text_annotations'] += 1
        stats['russian_text_characters'] += len(text)
    groups = collections.defaultdict(set)
    for page, texts in pages.items():
        for text in texts:
            groups[text].add(page)
    long_groups = [p for t, p in groups.items() if len(t.split()) >= 5 and len(p) > 1]
    return dict(images=len(image_ids), annotations=len(anns), categories=len(cat_ids),
                pages_with_russian_text=len(pages), counts=dict(stats),
                unique_normalized_russian_texts=len(groups),
                repeated_texts_across_pages=sum(len(p) > 1 for p in groups.values()),
                repeated_five_word_texts_across_pages=len(long_groups),
                pages_affected_by_five_word_repeats=len(set().union(*long_groups)) if long_groups else 0,
                russian_text_polygon_status=dict(geometry),
                russian_text_geometry_by_category={str(k): dict(v) for k,v in sorted(category_counts.items())},
                writer_independence='unknown; page IDs are not writer IDs',
                scope='Metadata only; no OCR, model training, image deduplication or independence claim')


VAL_SHA256 = '58906cc9cdad2514597a20ec9dfb2ff9663f14e65f67f7c2af6b8706ccd398e7'

def split_overlap(test, val):
    """Compare publisher test/validation metadata without exporting labels or paths."""
    def collect(data):
        names = set()
        missing = 0
        for image in data['images']:
            name = image.get('file_name')
            if not isinstance(name, str) or not name.strip():
                missing += 1
                continue
            names.add(name.replace('\\', '/').strip())
        texts = set()
        for ann in data['annotations']:
            attrs = ann.get('attributes')
            raw = attrs.get('translation') if isinstance(attrs, dict) else None
            if isinstance(raw, str):
                text = ' '.join(unicodedata.normalize('NFC', raw).casefold().split())
                if re.search(r'[а-яё]', text):
                    texts.add(text)
        return names, missing, texts
    tn, tm, tt = collect(test)
    vn, vm, vt = collect(val)
    shared = tt & vt
    return dict(test_unique_file_names=len(tn), validation_unique_file_names=len(vn),
                test_missing_file_names=tm, validation_missing_file_names=vm,
                shared_file_names=len(tn & vn), test_unique_texts=len(tt),
                validation_unique_texts=len(vt), shared_normalized_texts=len(shared),
                shared_multiword_texts=sum(len(t.split()) >= 2 for t in shared),
                shared_five_word_texts=sum(len(t.split()) >= 5 for t in shared),
                scope='Exact file names and annotation text only; no image byte or writer independence claim')

def split_selftest():
    def fixture(names, texts):
        return dict(images=[dict(file_name=x) for x in names],
                    annotations=[dict(attributes={'translation': x}) for x in texts])
    secret = 'Очень длинная строка секретного текста'
    for n in range(1,201):
        a = fixture(['folder/'+str(i) for i in range(n)], [secret, 'слово', 'другой текст'])
        b = fixture(['folder\\'+str(i) for i in range(n//2,n+1)], [secret.upper(), 'СЛОВО', 'новый текст'])
        r = split_overlap(a,b)
        assert r['shared_file_names'] == n-n//2
        assert r['shared_normalized_texts'] == 2 and r['shared_multiword_texts'] == 1
        assert r['shared_five_word_texts'] == 1
        assert secret not in json.dumps(r,ensure_ascii=False) and 'folder' not in json.dumps(r)
    print('PASS: 200 split overlap scenarios and aggregate-only output')

def read_pinned(path, checksum, expected_size=None):
    path = Path(path)
    size = path.stat().st_size
    if not 0 < size <= 15000000 or (expected_size is not None and size != expected_size):
        raise ValueError('Pinned annotation size mismatch')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Pinned annotation SHA256 mismatch')
    return json.loads(raw)

def probe(path, validation=None):
    test = read_pinned(path, SHA256, SIZE)
    result = audit(test)
    if validation is not None:
        val = read_pinned(validation, VAL_SHA256)
        val_report = audit(val)
        if not val_report['pages_with_russian_text']:
            raise ValueError('Validation annotation schema yields no Russian text')
        result['validation_sha256'] = VAL_SHA256
        result['validation_metadata'] = val_report
        result['test_validation_overlap'] = split_overlap(test, val)
    if not result['pages_with_russian_text']:
        raise ValueError('No Russian text annotations recognized; schema requires inspection')
    return dict(source='ai-forever/school_notebooks_RU', revision=REVISION,
                annotation_sha256=SHA256, license='MIT (dataset card)', result=result)


def selftest():
    secret = 'Секретные слова точно не надо печатать'
    data = dict(images=[{'id': 1}, {'id': 2}], categories=[{'id': 1}], annotations=[
        dict(id=1, image_id=1, category_id=1, attributes={'translation': secret}),
        dict(id=2, image_id=2, category_id=1, attributes={'translation': secret.upper()}),
        dict(id=3, image_id=2, category_id=1, attributes={'translation': {}})])
    out = audit(data)
    assert out['repeated_five_word_texts_across_pages'] == 1
    assert out['pages_affected_by_five_word_repeats'] == 2
    assert out['counts']['missing_or_nonstring_translation'] == 1
    assert secret not in json.dumps(out, ensure_ascii=False)
    for n in range(1, 201):
        sample = dict(images=[{'id': i} for i in range(n)], categories=[{'id': 1}],
                      annotations=[dict(id=i, image_id=i, category_id=1, attributes={'translation': secret}) for i in range(n)])
        r = audit(sample)
        assert r['pages_with_russian_text'] == n
        assert r['unique_normalized_russian_texts'] == 1
        assert r['pages_affected_by_five_word_repeats'] == (n if n > 1 else 0)
    for bad in (dict(data, images=[{'id': 1}, {'id': 1}]), dict(data, images=[]), dict(data, categories=[])):
        try:
            audit(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('Malformed metadata accepted')
    # Optional polygon IDs, unlike required image/category IDs, cannot be
    # used as keys: duplicate IDs must not cause lost annotation rows.
    optional = dict(data, annotations=[dict(id=7, image_id=1, category_id=1, attributes={'translation': secret}),
        dict(id=7, image_id=2, category_id=1, attributes={'translation': secret}),
        dict(image_id=2, category_id=1, attributes={'translation': secret}),
        dict(id=[], image_id=1, category_id=1, attributes={'translation': secret})])
    r = audit(optional)
    assert r['annotations'] == 4 and r['counts']['russian_text_annotations'] == 4
    assert r['counts']['repeated_annotation_id'] == 1
    assert r['counts']['missing_annotation_id'] == 1 and r['counts']['invalid_annotation_id'] == 1
    for n in range(1, 201):
        rows = [dict(id=1, image_id=1 + i % 2, category_id=1, attributes={'translation': secret}) for i in range(n)]
        r = audit(dict(data, annotations=rows))
        assert r['annotations'] == n and r['counts']['russian_text_annotations'] == n
        assert r['counts'].get('repeated_annotation_id', 0) == n - 1
    print('PASS: 200 repeated polygon ID scenarios; all annotation rows preserved')
    valid = [0,0,10,0,10,10,0,10]
    img = dict(width=10, height=10)
    assert polygon_status(valid, img) == 'valid'
    assert polygon_status([valid], img) == 'valid'
    assert polygon_status(valid, {}) == 'valid_dimensions_unknown'
    assert polygon_status(None, img) == 'missing'
    assert polygon_status([0,0,1,1,2,2], img) == 'degenerate'
    assert polygon_status([0,0,11,0,0,10], img) == 'outside'
    for bad in ([], {}, [0,0,1,2,3], [0,0,1,2,float('nan'),0], [0,0,True,2,3,4], [valid, []], [0,0,10**500,0,0,1]):
        assert polygon_status(bad, img) == 'invalid'
    for n in range(1,201):
        poly = [0,0,n,0,n,n,0,n]
        assert polygon_status(poly, dict(width=n,height=n)) == 'valid'
        assert polygon_status(poly, dict(width=n/2,height=n)) == 'outside'
    print('PASS: 200 polygon geometry scenarios and malformed coordinate guards')
    print('PASS: 200 metadata scale scenarios, privacy and invalid reference guards')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest', action='store_true')
    p.add_argument('--annotations', type=Path)
    p.add_argument('--validation', type=Path)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    if a.selftest:
        selftest()
        split_selftest()
    else:
        if not a.annotations or not a.output:
            p.error('Supply --annotations and --output; download the pinned JSON separately: ' + URL)
        result = probe(a.annotations, a.validation)
        a.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))
