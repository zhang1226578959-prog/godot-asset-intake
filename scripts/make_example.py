#!/usr/bin/env python3
from pathlib import Path
import argparse
from PIL import Image, ImageDraw

def generate(inbox):
    inbox=Path(inbox)
    names=["sample_icon.png","sample_sheet.png"]
    if any((inbox/n).exists() for n in names):
        raise FileExistsError("example input exists; select another inbox")
    inbox.mkdir(parents=True,exist_ok=True)
    colors=["#18314B","#F4D35E","#EE964B"]
    im=Image.new("RGBA",(16,16),(0,0,0,0))
    d=ImageDraw.Draw(im); d.rectangle((3,4,12,12),fill=colors[0]); d.rectangle((4,5,11,10),fill=colors[1]); d.rectangle((6,6,9,9),fill=colors[2])
    im.save(inbox/names[0])
    sheet=Image.new("RGBA",(32,16),"#FF00FF")
    d=ImageDraw.Draw(sheet)
    for x,shift in ((0,0),(16,1)):
        d.rectangle((x+4,3+shift,x+10,12+shift),fill=colors[0])
        d.rectangle((x+5,4+shift,x+9,9+shift),fill=colors[1])
        d.point((x+8,6+shift),fill=colors[2])
    sheet.save(inbox/names[1])

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Generate generic original art intake example sprites.")
    p.add_argument("--inbox",type=Path,default=Path(__file__).resolve().parents[1]/"examples"/"inbox")
    args=p.parse_args(); generate(args.inbox); print(args.inbox)
