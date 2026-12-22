"""Build a local, disposable viewing copy of trusted drafts. Originals stay untouched."""
import argparse,base64,hashlib,json,os,re,secrets,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

def digest(b):return hashlib.sha256(b).hexdigest()
def b64(b):return base64.b64encode(b).decode("ascii")
def png(raw):return "data:image/png;base64,"+b64(raw)
def require(x,msg):
    if not x:raise ValueError(msg)
def execute(args,env=None):
    r=subprocess.run(args,capture_output=True,text=True,timeout=95,env=env)
    require(r.returncode==0,(r.stderr or r.stdout or 'Renderer failed')[:280])
def check_pptx(raw):
    from io import BytesIO
    with zipfile.ZipFile(BytesIO(raw)) as pkg:
        names=pkg.namelist()
        require(len(names)==len(set(names)), "PPTX 包含重复部件")
        require(pkg.testzip() is None, "PPTX ZIP 部件校验失败")
        for critical in ("[Content_Types].xml", "ppt/presentation.xml"):
            require(critical in names, "缺少 PPTX 必需部件")
            ET.fromstring(pkg.read(critical))
        parts=[k for k in pkg.namelist() if re.fullmatch(r"ppt/slides/slide[0-9]+\.xml",k)]
        require(parts,"No slides")
        for part in parts:
            slide=ET.fromstring(pkg.read(part))
            require(slide.tag.endswith("}sld"), "PPTX 页部件无效")
            require(slide.get("show") not in ("0", "false"), "PPTX 包含隐藏页，请用没有隐藏页的副本")
        for f in pkg.namelist():
            if f.endswith(".rels"):
                for rel in ET.fromstring(pkg.read(f)):
                    if rel.get("TargetMode")=="External" and not rel.get("Type","").endswith("/hyperlink"):
                        raise ValueError("Linked external media: use an embedded copy or a local PNG.")
    return len(parts)
def pptx_renderers():
    soffice=shutil.which("soffice") or shutil.which("libreoffice")
    poppler=shutil.which("pdftoppm")
    missing=[name for name,tool in (("LibreOffice（soffice）",soffice),("pdftoppm",poppler)) if not tool]
    return soffice,poppler,missing
def render_pptx(path):
    """Render a trusted PPTX to one PNG byte string per slide."""
    path=Path(path)
    slide_count=check_pptx(path.read_bytes())
    soffice,poppler,missing=pptx_renderers()
    require(not missing,"PPTX 预览缺少 "+ "、".join(missing))
    return _render_pptx(path,slide_count,soffice,poppler)
def _render_pptx(path, slide_count, soffice, poppler):
    with tempfile.TemporaryDirectory() as d:
        work=Path(d).resolve();env=os.environ.copy()
        for conf in ("/opt/homebrew/etc/fonts/fonts.conf","/usr/local/etc/fonts/fonts.conf"):
            if sys.platform=="darwin" and Path(conf).is_file():env.setdefault("FONTCONFIG_FILE",conf)
        execute([soffice,"-env:UserInstallation="+(work/"profile").as_uri(),"--headless","--convert-to","pdf","--outdir",str(work),str(path.resolve())],env)
        pdf=work/(path.stem+".pdf")
        require(pdf.is_file(),"LibreOffice produced no PDF")
        execute([poppler,"-scale-to","1440","-png",str(pdf),str(work/"plate")])
        pages=sorted(work.glob('plate-*.png'),key=lambda p:int(p.stem.split('-')[-1]))
        require(slide_count==len(pages),"Rendered slide count differs. Check hidden slides.")
        return [p.read_bytes() for p in pages]
def embed(path,raw):
    ext=path.suffix.lower()[1:]
    require(ext in ('png','jpg','jpeg','html','pptx'),"Use a PNG, JPEG, PPTX or self-contained HTML.")
    result={'kind':ext,'data':b64(raw)}
    if ext=='pptx':
        slide_count=check_pptx(raw)
        soffice,poppler,missing=pptx_renderers()
        if missing:
            result['preview_notice']="缺少 "+ "、".join(missing)+"，此稿未预览。可下载原件，用本机演示软件打开。本题暂不可记录取舍。"
        else:
            result['pages']=[png(p) for p in _render_pptx(path,slide_count,soffice,poppler)]
    elif ext=='html':
        s=raw.decode("utf-8-sig")
        require(re.search(r'(?i)<(?:html|body|!doctype|main|script|div)\b',s),"Unreadable HTML")
    else:
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(raw)) as im:
            require(im.format in ("PNG","JPEG") and not im.is_animated,"Only static PNG/JPEG")
            im.verify()
    return result
def build(tasks,out,blind=False):
    require(isinstance(tasks,list) and tasks,"No work to show")
    require(not out.exists(),"Choose a new output folder")
    db={};groups=[];key=[];files={};warnings=[]
    for task in tasks:
        title=task['title']
        prompt=task.get('prompt','')
        paths=task['files']
        require(isinstance(title,str) and title.strip() and isinstance(prompt,str),"Invalid title or prompt")
        require(isinstance(paths,list) and paths and all(isinstance(p,str) and p for p in paths),"Missing files")
        require(len(paths)==len(set(str(Path(p).resolve()) for p in paths)),"Duplicate path in a task")
        units=[]
        for idx,name in enumerate(paths):
            path=Path(name);raw=path.read_bytes();h=digest(raw)
            if h not in db:db[h]=embed(path,raw)
            if 'preview_notice' in db[h]:
                warnings.append(f"第 {len(groups)+1} 题第 {idx+1} 份输入：{db[h]['preview_notice']}")
            files[path]=h
            units.append({'id':h,'number':idx+1,'source':path.name})
        if blind:secrets.SystemRandom().shuffle(units)
        refs=[]
        for i,u in enumerate(units):
            u['tag']=str(i+1).zfill(2)
            refs.append({'id':u['id'],'label':u['tag'] if blind else u['tag']+' · '+u['source']})
        groups.append(dict(title=title,prompt=prompt,entries=refs))
        key.append(dict(title=title,order=units))
    require(all(digest(f.read_bytes())==h for f,h in files.items()),"Source changed while rendering")
    template=Path(__file__).with_name("folio.html.in").read_text(encoding="utf8")
    token=secrets.token_hex(8)
    payload=dict(blind=blind,groups=groups,assets=db,edition=token)
    data=json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    page=template.replace('/*PAYLOAD*/',data).encode()
    receipt=dict(edition=token,html_sha256=digest(page),tasks=key)
    out.mkdir(parents=True)
    (out/'index.html').write_bytes(page)
    (out/'private.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
    receipt=dict(directory=str(out),tasks=len(key),works=sum(len(k['order']) for k in key),html_sha256=digest(page))
    if warnings:receipt['warnings']=warnings
    return receipt
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('files',nargs='*')
    cli.add_argument('--title',default='作品对照')
    cli.add_argument('--prompt',default='')
    cli.add_argument('--list',type=Path,help="Trusted local task list. File paths relative to this list.")
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--blind',action='store_true',help='Shuffle and conceal names in the normal UI. See references/folio.md for limitations.')
    a=cli.parse_args()
    try:
        require(bool(a.files)!=bool(a.list),"Give either files or --list")
        if a.list:
            tasks=json.loads(a.list.read_text(encoding="utf8"))
            require(isinstance(tasks,list),"Expected an array")
            for row in tasks:
                require(isinstance(row['files'],list),"Expected files list")
                row['files']=[str(a.list.parent/p) for p in row['files']]
        else:tasks=[dict(title=a.title,prompt=a.prompt,files=a.files)]
        receipt=build(tasks,a.out,a.blind)
        for warning in receipt.get('warnings',[]):
            print(f"棱镜选稿提示：{warning}",file=sys.stderr)
        print(json.dumps(receipt,ensure_ascii=False))
    except (KeyError,TypeError,ValueError,OSError,ImportError,subprocess.SubprocessError,ET.ParseError,zipfile.BadZipFile) as exc:cli.error(str(exc))
if __name__=='__main__':main()
