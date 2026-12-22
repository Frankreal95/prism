"""Find an optional counterexample by reader problem, without network or inference."""
from pathlib import Path
import argparse,json,re,unicodedata

INDEX=Path(__file__).resolve().parents[1]/'references'/'cases.json'
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def load(path=INDEX):
    rows=json.loads(Path(path).read_text(encoding='utf-8')); ids=set()
    if not isinstance(rows,list):raise ValueError('Expected a list of cases')
    for row in rows:
        if not isinstance(row,dict) or not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','title','source','move','risk','kind','when')):
            raise ValueError('Case requires id, title, kind, source, when, move and risk')
        if row['id'] in ids or row['kind'] not in ('public','experiment','reader'):raise ValueError('Duplicate ID or invalid kind')
        ids.add(row['id'])
        for field in ('triggers','media'):
            if not isinstance(row.get(field),list) or not row[field] or not all(isinstance(x,str) and norm(x) for x in row[field]):
                raise ValueError('Expected nonempty '+field)
    return rows
def rank(query,rows,medium=None,limit=2):
    if limit<1:raise ValueError('limit must be positive')
    q=norm(query);found=[]
    for row in rows:
        matches=[]
        for t in dict.fromkeys(map(norm,row['triggers'])):
            if len(t)<2:continue
            if re.fullmatch('[a-z0-9 -]+',t):
                if re.search(r'(?<![a-z0-9])'+re.escape(t)+r'(?![a-z0-9])',q):matches.append(t)
            elif t in q:matches.append(t)
        if not matches:continue
        score=(len(matches),int(medium in row['media']),max(map(len,matches)))
        payload={k:row[k] for k in ['id','title','kind','source','when','move','risk','images'] if k in row}
        found.append((score,dict(payload,matched=matches)))
    return [row for _,row in sorted(found,key=lambda x:x[0],reverse=True)[:limit]]
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('query');p.add_argument('--library',default=INDEX,type=Path);p.add_argument('--medium');p.add_argument('--limit',type=int,default=2)
    a=p.parse_args()
    try:print(json.dumps(rank(a.query,load(a.library),a.medium,a.limit),ensure_ascii=False,indent=2))
    except (ValueError,OSError) as e:p.error(str(e))
