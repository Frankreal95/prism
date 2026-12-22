"""Recover exactly the drafts mentioned in a local folio record. No voting or execution."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

AXES = {'art': '美术', 'task': '任务', 'overall': '综合'}
OTHER = {'skip':'未判断', 'none':'都不选', 'tie':'相当', 'recognized':'认出来源'}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def recover(page, ballot, out):
    require(not out.exists(), '请指定新的输出目录')
    record = json.loads(ballot.read_text(encoding='utf-8'))
    body = page.read_text(encoding='utf-8').partition('\nconst kit=')[2]
    require(body, '请使用棱镜选稿室生成的原始页面')
    kit, end = json.JSONDecoder().raw_decode(body)
    require(body[end:].startswith(';') and kit['edition'] and kit['edition'] == record['edition'],
            '这份记录与选稿室不匹配')
    require(isinstance(record['records'], list) and record['records'], '记录为空，请先在页面记下取舍')
    drafts = {}
    notes = ['本次取舍　仅供当前创作参考。每条保留对照双方，未判断和双退不推定赢家。']
    seen = set()
    for r in record['records']:
        i, pair = r['item'], r['pair']
        require(type(i) is int and 1 <= i <= len(kit['groups']), '题号无效')
        g = kit['groups'][i - 1]
        index = {u['label']: (n, u['id']) for n, u in enumerate(g['entries'], 1)}
        require(isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1]
                and all(isinstance(k, str) and k in index for k in pair), '版本组合无效')
        key = (i, *sorted(pair))
        require(key not in seen, '同一组版本出现多份记录，请核对')
        seen.add(key)
        labels = dict(OTHER)
        notes.append('\n%02d  %s' % (i, g['title']))
        for label in pair:
            n, sha = index[label]
            asset = kit['assets'][sha]
            ext = asset['kind']
            require(ext in ('html','pptx','png','jpg','jpeg'), '原件类型无效')
            name = f'{i:02d}-{n:02d}.{ext}'
            if name not in drafts:
                data = base64.b64decode(asset['data'], validate=True)
                require(hashlib.sha256(data).hexdigest() == sha, '原件哈希不符')
                drafts[name] = data
            labels[label] = name
            notes.append(f'  {label}   {name}')
        notes.append('　'.join(title + '  ' + labels[r[k]] for k,title in AXES.items()))
        require(isinstance(r['note'], str), '备注格式无效')
        if r['note'].strip():
            notes.append('原备注  ' + r['note'])
    out.mkdir(parents=True)
    for name, data in drafts.items():
        (out/name).write_bytes(data)
    (out/'取舍.txt').write_text('\n'.join(notes) + '\n', encoding='utf-8')
    return len(drafts)

if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('page', type=Path)
    cli.add_argument('record', type=Path)
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    try:
        count = recover(args.page, args.record, args.out)
        print(f'已另存 {count} 份原件与取舍.txt')
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        cli.error(str(exc))
