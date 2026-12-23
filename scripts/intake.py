#!/usr/bin/env python3
"""Pixel PNG handoff: registry -> review -> explicit approved install."""
import argparse
from collections import deque
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import sys
import tempfile
from PIL import Image

ID=re.compile(r"[a-z0-9][a-z0-9_-]{0,100}")
NAME=re.compile(r"([a-z0-9][a-z0-9_-]{0,100})(?:@([1-9][0-9]*)x([1-9][0-9]*))?\.png")
REQUIRED={"id","kind","w","h","target","status"}
KINDS={"prop","icon","sheet","tile","fx","ui","backdrop"}

def sha(path):
    with path.open("rb") as f:
        h=hashlib.sha256()
        for chunk in iter(lambda: f.read(1024*1024),b''): h.update(chunk)
        return h.hexdigest()

def spec_hash(row):
    data=json.dumps({k:v for k,v in row.items() if k!="status"},sort_keys=True,ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()

def load_registry(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not REQUIRED<=set(reader.fieldnames) or len(set(reader.fieldnames))!=len(reader.fieldnames):
            raise ValueError("registry missing required headers or has duplicate columns")
        rows={}
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("wrong CSV field count")
            row={k:v.strip() for k,v in row.items()}
            id=row["id"]
            if not ID.fullmatch(id) or id in rows:
                raise ValueError(f"invalid/duplicate registry ID {id!r}")
            rows[id]=row
        return rows

def select_ids(rows,ids,default):
    ids=ids or default
    if len(ids)!=len(set(ids)): raise ValueError("duplicate requested id")
    if any(id not in rows for id in ids): raise ValueError("requested ID is not in registry")
    return ids

def within(path,root):
    root=root.resolve()
    path=path.resolve()
    try:
        path.relative_to(root)
    except ValueError:
        raise ValueError(f"path escapes intended root: {path}")
    return path

def integer(row,name,default=0):
    raw=row.get(name,"")
    if not raw: return default
    if not raw.isdecimal() or int(raw)<1 or int(raw)>16384:
        raise ValueError(f"{name} must be an integer 1..16384")
    return int(raw)

def parse_color(s):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}",s):
        raise ValueError(f"invalid color {s!r}")
    return tuple(bytes.fromhex(s[1:]))

def ok_lab(rgb):
    def lin(x):
        x=x/255
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    r,g,b=map(lin,rgb)
    l=(.4122214708*r+.5363325363*g+.0514459929*b)**(1/3)
    m=(.2119034982*r+.6806995451*g+.1073969566*b)**(1/3)
    s=(.0883024619*r+.2817188376*g+.6299787005*b)**(1/3)
    return (.2104542553*l+.7936177850*m-.0040720468*s,
            1.9779984951*l-2.4285922050*m+.4505937099*s,
            .0259040371*l+.7827717662*m-.8086757660*s)

def cut_border_key(img,key):
    w,h=img.size
    pix=img.load()
    frontier=deque([(x,y) for x in range(w) for y in (0,h-1)]+[(x,y) for y in range(h) for x in (0,w-1)])
    seen=set(); count=0
    while frontier:
        x,y=frontier.popleft()
        if (x,y) in seen or not (0<=x<w and 0<=y<h):
            continue
        seen.add((x,y))
        if pix[x,y][:3]!=key:
            continue
        if pix[x,y][3]:
            pix[x,y]=(0,0,0,0); count+=1
        frontier.extend(((x-1,y),(x+1,y),(x,y-1),(x,y+1)))
    return count

def nonuniform_blocks(img,scale):
    # An integer-scaled true pixel image must have identical blocks.
    pix=img.load(); w,h=img.size; bad=0
    for y in range(0,h,scale):
        for x in range(0,w,scale):
            color=pix[x,y]
            # All fully transparent pixels represent the same visual value.
            def same(p): return p==color or (p[3]==color[3]==0)
            if any(not same(pix[xx,yy]) for yy in range(y,y+scale) for xx in range(x,x+scale)):
                bad+=1
    return bad

def checker(img,size):
    w,h=size
    base=Image.new("RGBA",size,(52,58,68,255)); p=base.load()
    for y in range(h):
        for x in range(w):
            if (x//8+y//8)%2: p[x,y]=(80,85,96,255)
    base.alpha_composite(img,((w-img.width)//2,(h-img.height)//2));return base

def preview(src,checked):
    # Fit both sides identically with nearest neighbour for integer pixel comparisons.
    size=checked.size
    scale=max(1,min(4,512//max(size)))
    fit=(max(1,min(512,size[0]*scale)),max(1,min(512,size[1]*scale)))
    def panel(im):
        im=im.copy()
        if im.width>fit[0] or im.height>fit[1]:
            im.thumbnail(fit,Image.Resampling.NEAREST)
        elif im.size!=fit:
            s=max(1,min(fit[0]//im.width,fit[1]//im.height))
            im=im.resize((im.width*s,im.height*s),Image.Resampling.NEAREST)
        return checker(im,fit)
    out=Image.new("RGBA",(fit[0]*2+4,fit[1]),(27,34,47,255))
    out.paste(panel(src),(0,0));out.paste(panel(checked),(fit[0]+4,0));return out

def one_check(id,row,inbox,filename,out,args):
    entry={"id":id,"source":filename,"spec_sha256":spec_hash(row),"errors":[],"warnings":[],"notes":[]}
    errors=entry["errors"];warn=entry["warnings"];notes=entry["notes"]
    try:
        srcpath=within(inbox/filename,inbox)
        entry["source_sha256"]=sha(srcpath)
        match=NAME.fullmatch(filename)
        if not match or match[1]!=id: raise ValueError("invalid delivery filename")
        kind=row["kind"]
        if kind not in KINDS: raise ValueError(f"unknown kind {kind!r}")
        w,h=integer(row,"w"),integer(row,"h")
        if not w or not h: raise ValueError("w,h are required positive integers")
        if match[2] and (int(match[2]),int(match[3]))!=(w,h):
            raise ValueError("@WxH filename does not match registry target")
        fw,fh=integer(row,"frame_w"),integer(row,"frame_h")
        if bool(fw)!=bool(fh) or (fw and (w%fw or h%fh)):
            raise ValueError("frame dimensions must both be present and divide canvas")
        alpha=row.get("alpha","") or "binary"
        if alpha not in {"binary","any","opaque"}: raise ValueError("invalid alpha mode")
        if kind=="backdrop": alpha="opaque"
        allowempty=(row.get("allow_empty_frames","") or "false").lower()
        if allowempty not in {"true","false"}: raise ValueError("allow_empty_frames must be true/false")
        with Image.open(srcpath) as src:
            if src.format!="PNG" or getattr(src,"n_frames",1)!=1:
                raise ValueError("expected one-frame PNG")
            if src.width*src.height>16_777_216:
                raise ValueError("image too large for this checker (16M pixels)")
            im=src.convert("RGBA")
        original=im.copy()
        key=row.get("key_color","")
        if key:
            if alpha=="opaque": raise ValueError("opaque asset cannot request transparent key")
            count=cut_border_key(im,parse_color(key));notes.append(f"key-color pixels removed: {count}")
        if im.size!=(w,h):
            if (kind=="backdrop" or not args.normalize_integer_scale or im.width%w or im.height%h
                or im.width//w!=im.height//h or im.width//w<2):
                raise ValueError(f"image dimensions {im.size} do not match {(w,h)} (integer normalization required if eligible)")
            scale=im.width//w
            bad=nonuniform_blocks(im,scale)
            if bad: warn.append(f"{bad} enlarged blocks are not uniform; review nearest reduction carefully")
            im=im.resize((w,h),Image.Resampling.NEAREST);notes.append(f"nearest shrink from scale {scale}")
        if not im.getchannel("A").getbbox(): errors.append("fully transparent asset")
        alpha_hist=im.getchannel("A").histogram()
        if alpha=="opaque" and alpha_hist[255]!=w*h:errors.append("opaque asset contains transparent pixels")
        if alpha=="binary" and sum(alpha_hist[1:255]):errors.append("fractional alpha not allowed")
        palette=[parse_color(x.strip()) for x in row.get("palette","").split(";") if x.strip()]
        if palette:
            pal_lab=[ok_lab(c) for c in palette]
            color_counts=im.getcolors(maxcolors=w*h) or []
            colors={rgba[:3] for n,rgba in color_counts if rgba[3] and rgba[:3] not in palette}
            if colors and not args.snap_palette:
                errors.append(f"{len(colors)} visible colors outside contract palette")
            elif colors:
                mapping={}; far=0;visible=0
                for n,rgba in color_counts:
                    if not rgba[3]:continue
                    visible+=n;rgb=rgba[:3]
                    if rgb in palette:continue
                    lab=ok_lab(rgb)
                    distances=[sum((a-b)**2 for a,b in zip(lab,p)) for p in pal_lab]
                    i=min(range(len(palette)),key=distances.__getitem__)
                    mapping[rgb]=palette[i]
                    if distances[i]>.06**2:far+=n
                fraction=far/max(1,visible)
                if fraction>.25:errors.append(f"{fraction:.0%} visible pixels far from palette")
                elif fraction>.08:warn.append(f"{fraction:.0%} visible pixels far from palette")
                im.putdata([(*mapping.get(rgba[:3],rgba[:3]),rgba[3]) if rgba[3] else rgba for rgba in im.getdata()])
                notes.append(f"palette snapped ({len(mapping)} distinct visible colors)")
        if fw and allowempty!="true":
            for y in range(0,h,fh):
                for x in range(0,w,fw):
                    if not im.crop((x,y,x+fw,y+fh)).getchannel("A").getbbox():
                        errors.append(f"empty frame at {x//fw},{y//fh}")
        checked=out/(id+".png"); shown=out/(id+"_preview.png")
        im.save(checked);preview(original,im).save(shown)
        entry.update(staged=checked.name,staged_sha256=sha(checked),preview=shown.name)
    except (OSError,ValueError,Image.DecompressionBombError) as exc:
        errors.append(str(exc))
    entry["passed"]=not errors
    return entry

def report_markdown(entries,extra):
    lines=["# Asset review","","Left = input; right = staged image. Static checks do not establish visual approval.",""]
    if extra: lines+=["## Batch errors",*["- "+e for e in extra],""]
    for id,entry in entries.items():
        lines += [f"## {id}: {'PASS' if entry['passed'] else 'FAIL'}",""]
        for label in ("errors","warnings","notes"):
            lines += [f"- {label}: {x}" for x in entry.get(label,[])]
        if entry.get("preview"):lines.append(f"- Preview: {entry['preview']}")
        lines.append("")
    return "\n".join(lines)+"\n"

def check(args):
    rows=load_registry(args.registry)
    inbox=args.inbox.resolve();out=args.review_dir.resolve()
    if inbox==out or out in inbox.parents or inbox in out.parents:
        raise ValueError("review and inbox directories must be separate (neither contains the other)")
    if out.exists() and any(out.iterdir()) and not args.replace_review:
        raise ValueError("review directory is not empty; use new directory or --replace-review")
    out.mkdir(parents=True,exist_ok=True)
    candidates={}; extra=[]
    for f in sorted(inbox.iterdir()):
        if not f.is_file() or f.suffix.lower()!=".png":continue
        m=NAME.fullmatch(f.name)
        if not m or m[1] not in rows:
            if not args.ids:extra.append(f"unknown/invalid delivery: {f.name}")
            continue
        candidates.setdefault(m[1],[]).append(f.name)
    ids=select_ids(rows,args.ids,list(candidates))
    entries={}
    if not ids:extra.append("no matching deliveries")
    for id in ids:
        files=candidates.get(id,[])
        if len(files)!=1:
            entries[id]={"id":id,"passed":False,"errors":[f"expected one delivery; found {len(files)}"],"warnings":[],"notes":[]}
        else:entries[id]=one_check(id,rows[id],inbox,files[0],out,args)
    manifest={"version":1,"entries":entries,"batch_errors":extra}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    (out/"report.md").write_text(report_markdown(entries,extra),encoding="utf-8")
    for id,e in entries.items():
        print(f"{'PASS' if e['passed'] else 'FAIL'} {id}: {len(e['errors'])} errors, {len(e['warnings'])} warnings")
        for err in e["errors"]:print("  "+err)
    for err in extra:print("FAIL "+err)
    return 0 if not extra and all(e["passed"] for e in entries.values()) else 1

def relative_target(value):
    if value.startswith("res://"):value=value[6:]
    if "\\" in value or not value or ":" in value or PureWindowsPath(value).is_absolute():
        raise ValueError("target/asset-root must be a normalized POSIX relative path (res:// allowed)")
    parts=value.split("/")
    if any(p in {"",".",".."} or not re.fullmatch(r"[A-Za-z0-9_. -]+",p) or p.endswith((".", " "))
           for p in parts):
        raise ValueError(f"unsafe path component: {value}")
    # Reject device aliases on Windows, regardless of current OS.
    if any(re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",p.split(".")[0]) for p in parts):
        raise ValueError(f"reserved device path: {value}")
    return Path(*PurePosixPath(value).parts)

def install(args):
    rows=load_registry(args.registry)
    inbox=args.inbox.resolve(); reviewed=args.review_dir.resolve()
    m=json.loads((reviewed/"manifest.json").read_text(encoding="utf-8"))
    if m.get("version")!=1 or m.get("batch_errors"):raise ValueError("invalid/failed batch review manifest")
    ids=select_ids(rows,args.ids,[id for id in m["entries"] if id in rows and rows[id]["status"].lower()=="approved"])
    if not ids:raise ValueError("no selected approved assets")
    project=args.project.resolve()
    if not (project/"project.godot").is_file():raise ValueError("expected a Godot project.godot at --project")
    root=within(project/relative_target(args.asset_root),project)
    plan=[];targets=set()
    for id in ids:
        row=rows[id];e=m["entries"].get(id)
        if row["status"].lower()!="approved":raise ValueError(f"{id}: not approved")
        if not e or not e.get("passed") or e.get("errors") or spec_hash(row)!=e.get("spec_sha256"):
            raise ValueError(f"{id}: review missing, failed, or registry changed")
        file=e.get("source","");matched=NAME.fullmatch(file)
        if not matched or matched[1]!=id or e.get("staged")!=id+".png":
            raise ValueError(f"{id}: unsafe review manifest filenames")
        source=within(inbox/file,inbox);checked=within(reviewed/(id+".png"),reviewed)
        if sha(source)!=e.get("source_sha256") or sha(checked)!=e.get("staged_sha256"):
            raise ValueError(f"{id}: source or reviewed PNG changed")
        target=within(project/relative_target(row["target"]),root)
        if target.suffix.lower()!=".png":raise ValueError(f"{id}: target must be PNG")
        if target==source or target==checked:raise ValueError(f"{id}: target equals source/review file")
        norm=str(target).casefold()
        if norm in targets:raise ValueError(f"{id}: duplicate destination")
        targets.add(norm)
        same=target.is_file() and sha(target)==e["staged_sha256"]
        if target.exists() and not target.is_file():raise ValueError(f"{id}: target isn't regular file")
        if target.exists() and not same and not args.replace_existing:
            raise ValueError(f"{id}: existing different target; replacement not authorized")
        plan.append((id,checked,target,same,row.get("replaces","")))
    print("APPLY" if args.apply else "DRY RUN (no files copied)")
    for id,src,dst,same,replaces in plan:
        print(f"{'UNCHANGED' if same else 'COPY'} {id} -> {dst.relative_to(project).as_posix()}")
        if replaces:print(f"  separately review old reference: {replaces}")
    if args.apply:
        for id,src,dst,same,_ in plan:
            if same:continue
            # Each copy replaces as one filesystem move after copying; do not overwrite
            # a concurrently created target without the replacement flag.
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst=within(dst,root)
            with tempfile.NamedTemporaryFile(dir=dst.parent,prefix=".intake-",suffix=".tmp",delete=False) as f:
                temp=Path(f.name)
            try:
                shutil.copyfile(src,temp)
                if dst.exists() and not args.replace_existing:raise ValueError(f"{id}: target appeared during install")
                if sha(temp)!=m["entries"][id]["staged_sha256"]:raise ValueError(f"{id}: staged PNG changed during copy")
                temp.replace(dst)
            finally:
                if temp.exists():temp.unlink()
    return 0

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for cmd in ("check","install"):
        s=sub.add_parser(cmd)
        s.add_argument("--registry",type=Path,required=True)
        s.add_argument("--inbox",type=Path,required=True)
        s.add_argument("--review-dir",type=Path,required=True)
        s.add_argument("--ids",nargs="+")
        if cmd=="check":
            s.add_argument("--normalize-integer-scale",action="store_true")
            s.add_argument("--snap-palette",action="store_true")
            s.add_argument("--replace-review",action="store_true")
        else:
            s.add_argument("--project",type=Path,required=True)
            s.add_argument("--asset-root",default="art")
            s.add_argument("--apply",action="store_true")
            s.add_argument("--replace-existing",action="store_true")
    args=p.parse_args(argv)
    try:return check(args) if args.cmd=="check" else install(args)
    except (OSError,ValueError,KeyError,TypeError) as exc:print(f"error: {exc}",file=sys.stderr);return 2

if __name__=="__main__":
    sys.exit(main())
