"""Build from the private 20-column Adwya JSON rows or check the committed export offline."""
import argparse, datetime as dt, hashlib, json, math, re
from collections import Counter, defaultdict
from pathlib import Path
from decimal import Decimal
ROOT = Path(__file__).resolve().parent
DATA = ROOT/'data/plus.json'
SAMPLE = ROOT/'samples/plus-sample.json'
REPORT = ROOT/'reports/validation.json'
MAN = ROOT/'manifest.json'
KEYS = 'adwya_id english arabic indexed_name gtin ingredient form manufacturer category rx_otc current_egp previous_egp unit_egp price_observation_date url page_last_modified collected_utc status listing_page notes'.split()
FIELDS = 'id name_en name_ar strength dosage_form pack_text reference_price_egp price_basis barcodes manufacturer active_ingredients source_updated_at is_active raw_source'.split()
def read(path):
    return json.loads(path.read_text(encoding='utf8'))
def encoded(obj, lines=False):
    if lines:
        return ('[\n'+',\n'.join(json.dumps(r,ensure_ascii=False,allow_nan=False,separators=(',',':')) for r in obj)+'\n]\n').encode()
    return (json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def require(cond,message):
    if not cond: raise ValueError(message)
def gtin(s):
    return (len(s) in (8,12,13,14) and s.isascii() and s.isdigit() and len(set(s))>1
            and sum(int(c)*(3 if i%2 else 1) for i,c in enumerate(s[::-1]))%10==0)
def meaningful(s):
    return None if re.fullmatch(r'coming soon[ .]*|n/?a|unknown|[-.]*',s.strip(),re.I) else s.strip()
def literal_pack(en):
    # Only a single explicit trailing count. Never parse a denominator as a pack.
    if re.search(r'\bstrips?\b|\d\s*[x×]\s*\d',en,re.I):return None
    found=list(re.finditer(r'(?<![\w/.,])\d+\s*/?\s*(?:f\.?\s*c\.?\s*|film coated |soft |hard )?(?:tabs?|tablets?|caps?|capsules?|amps?|ampoules?|vials?|sachets?|patches|suppositories)\b\.?',en,re.I))
    if len(found)!=1 or en[found[0].end():].strip() or en[:found[0].start()].rstrip().endswith('/'):return None
    return found[0][0]
def measures(name):
    result=defaultdict(set)
    for unit,pat in [('ml',r'ml\b|مل(?:لي)?(?![غججم])'),('mg',r'mg\b|مجم|ملغ'),('tablet',r'tab(?:lets?|s)?\b|قرص|[اأ]قراص'),('capsule',r'cap(?:sules?|s)?\b|كبسول')]:
        for number in re.findall(r'(?<![\d.,])(\d+(?:\.\d+)?)\s*(?:'+pat+')',name.lower()):
            result[unit].add(Decimal(number))
    return result
def project(raw):
    require(set(raw)==set(KEYS) and all(type(v)==str for v in raw.values()),'Unexpected raw format')
    j=raw['adwya_id']
    require(re.fullmatch('[0-9]+',j) and re.fullmatch(r'https://adwya\.org/medicine/[^?#/]+-'+j,raw['url']), 'Source ID or URL mismatch '+j)
    en=raw['english'].strip()
    require(re.search('[a-zA-Z]',en),'Missing English name '+j)
    ar=raw['arabic'] if re.search('[ء-ي]',raw['arabic']) else None
    issues=[]
    a,b=measures(en),measures(ar or '')
    if any(a[k].isdisjoint(b[k]) for k in a.keys() & b.keys()):issues.append('bilingual_quantity_conflict')
    if len(en)<4:issues.append('short_name')
    if re.search(r'n/?a yet|not available|discontinued',en,re.I):issues.append('availability_note')
    if raw['gtin'] and not gtin(raw['gtin']):issues.append('invalid_barcode')
    p=raw['current_egp']
    if not p:issues.append('missing_price')
    elif not re.fullmatch(r'\d+(?:\.\d{1,2})?',p) or Decimal(p)<=0:issues.append('invalid_price')
    elif Decimal(p)<1 or Decimal(p)>1000000:issues.append('price_outlier')
    if re.search(r'\bstrips?\b',en,re.I):issues.append('strip_basis_unclear')
    if any(i in issues for i in ['missing_price','invalid_price','price_outlier','strip_basis_unclear','bilingual_quantity_conflict','short_name']):
        price=None
    else:price=float(p)
    return dict(id=j,name_en=en,name_ar=ar,strength=None,dosage_form=meaningful(raw['form']),
        pack_text=literal_pack(en),reference_price_egp=price,price_basis='retail_pack' if price is not None else 'unknown',
        barcodes=[raw['gtin']] if raw['gtin'] else [],manufacturer=meaningful(raw['manufacturer']),
        active_ingredients=meaningful(raw['ingredient']),source_updated_at=None,is_active=None,raw_source=raw),issues
def audit(rows):
    require(isinstance(rows,list) and rows,'Missing catalogue')
    ids=Counter(r['id'] for r in rows)
    dup=[k for k,n in ids.items() if n>1]
    require(not dup,'Duplicate IDs '+str(dup))
    bars=defaultdict(list); names=defaultdict(list); review=defaultdict(list)
    for r in rows:
        j=r['id']
        expected,issues=project(r['raw_source'])
        require(set(r)==set(FIELDS) and r==expected,'Projection mismatch '+j)
        p=r['reference_price_egp']
        require(p is None or (type(p) in (int,float) and math.isfinite(p) and p>0),'Invalid price '+j)
        for code in r['barcodes']:bars[code].append(j)
        names[r['name_en'].casefold()].append(j)
        for reason in issues:review[reason].append(j)
    repeated={k:v for k,v in bars.items() if len(v)>1}
    for values in repeated.values():review['duplicate_barcode'].extend(values)
    for values in names.values():
        if len(values)>1:review['repeated_english_name'].extend(values)
    for reason in ['invalid_price','invalid_barcode','missing_price','price_outlier','duplicate_barcode']:
        review.setdefault(reason,[])
    return dict(product_count=len(rows),duplicate_ids=dup,duplicate_barcodes=repeated,
        missing_fields={k:sum(r[k] in (None,'',[]) for r in rows) for k in FIELDS},
        price_basis=dict(Counter(r['price_basis'] for r in rows)),
        invalid_prices=len(review['invalid_price']),invalid_barcodes=len(review['invalid_barcode']),
        records_needing_review=len(set().union(*review.values())),review_counts={k:len(v) for k,v in review.items()},
        review_ids_by_reason=dict(review))
def choose(rows,rep):
    index={r['id']:r for r in rows}; chosen={}
    def add(r):
        if len(chosen)<50:chosen[r['id']]=r
    for ids in rep['review_ids_by_reason'].values():
        for j in ids[:2]:add(index[j])
    for pattern in [r'10 tab',r'30 tab',r'60 ml',r'120 ml',r'20 cap',r'5 ml',r'15 gm']:
        for r in rows:
            if re.search(pattern,r['name_en'],re.I):add(r);break
    for r in [r for r in rows if r['barcodes']][:3]:add(r)
    forms=set()
    for r in rows:
        if r['dosage_form'] not in forms:
            forms.add(r['dosage_form']);add(r)
    for r in rows[::max(1,len(rows)//50)]:add(r)
    return list(chosen.values())
def build(path):
    raw=read(path)
    require(all(len(r)==len(KEYS) for r in raw),'Unexpected column count')
    rows=[project(dict(zip(KEYS,r)))[0] for r in raw]
    rows.sort(key=lambda r:int(r['id']))
    report=audit(rows)
    if DATA.exists():
        old={r['id']:r for r in read(DATA)}
        changed=[r['id'] for r in rows if r['id'] in old and any(r[k]!=old[r['id']][k] for k in
            ('name_en','name_ar','active_ingredients','manufacturer','dosage_form','barcodes','strength','pack_text'))]
        missing=sorted(old.keys()-{r['id'] for r in rows})
        if changed or missing:
            (ROOT/'pending-review.json').write_bytes(encoded(dict(changed=changed,missing=missing)))
            raise ValueError('Review identity changes in pending-review.json before replacing the snapshot')
    data=encoded(rows,True)
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    digest=hashlib.sha256(data).hexdigest()
    manifest=dict(provider_id='plus',schema_version=1,dataset_version=now[:10]+'-'+digest[:12],
        generated_at=now,source='https://adwya.org/medicines',source_description='Adwya directory and selected product pages, collected 2026-12-29',
        source_licence=None,attribution='Adwya.org — Egyptian Drug Encyclopedia',product_count=len(rows),
        file='data/plus.json',sha256=digest)
    for f,payload in [(DATA,data),(SAMPLE,encoded(choose(rows,report))),(REPORT,encoded(report)),(MAN,encoded(manifest))]:
        f.parent.mkdir(exist_ok=True);f.write_bytes(payload)
def check():
    rows=read(DATA);m=read(MAN);report=audit(rows)
    require(m['provider_id']=='plus' and m['schema_version']==1 and len(rows)==m['product_count'],'Manifest mismatch')
    require(m['generated_at'].endswith('Z') and dt.datetime.fromisoformat(m['generated_at'].replace('Z','+00:00')),'Invalid timestamp')
    require(m['sha256']==hashlib.sha256(DATA.read_bytes()).hexdigest(),'Checksum mismatch')
    require(read(REPORT)==report and read(SAMPLE)==choose(rows,report),'Stale report or sample')
    print('Validated',len(rows),'products and',len(read(SAMPLE)),'samples',m['sha256'])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path)
    args=parser.parse_args()
    if args.build:build(args.build)
    check()
