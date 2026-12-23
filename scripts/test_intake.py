#!/usr/bin/env python3
"""End-to-end review/install gate tests in isolated disposable projects."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from PIL import Image
from intake import check, install
from make_example import generate

ROOT=Path(__file__).resolve().parents[1]

class Intake(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="_test_",dir=ROOT)
        self.root=Path(self.temp.name)
        self.registry=self.root/"registry.csv"
        shutil.copyfile(ROOT/"examples"/"registry.csv",self.registry)
        self.inbox=self.root/"inbox";generate(self.inbox)
        self.review=self.root/"review";self.project=self.root/"game"
        self.project.mkdir();(self.project/"project.godot").write_text("; synthetic fixture\n")
        self.args=argparse.Namespace(registry=self.registry,inbox=self.inbox,review_dir=self.review,ids=None,
            normalize_integer_scale=False,snap_palette=False,replace_review=False,project=self.project,
            asset_root="art",apply=False,replace_existing=False)

    def tearDown(self):self.temp.cleanup()
    def alter(self,id,**values):
        with self.registry.open(encoding="utf-8",newline="") as f:
            reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
        for row in rows:
            if row["id"]==id:row.update(values)
        with self.registry.open("w",encoding="utf-8",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    def target(self,id="sample_icon"):return self.project/"art"/"final"/(id+".png")

    def test_workflow(self):
        self.assertEqual(check(self.args),0)
        self.assertTrue((self.review/"sample_icon_preview.png").is_file())
        self.assertFalse(self.target().exists())
        self.args.ids=["sample_icon"]
        with self.assertRaisesRegex(ValueError,"not approved"):install(self.args)
        self.alter("sample_icon",status="approved")
        self.assertEqual(install(self.args),0)
        self.assertFalse(self.target().exists())
        self.args.apply=True;self.assertEqual(install(self.args),0)
        self.assertTrue(self.target().is_file())
        self.assertEqual(self.target().read_bytes(),(self.review/"sample_icon.png").read_bytes())
        self.assertEqual(install(self.args),0) # identical no-op
        self.target().write_bytes(b"do not replace")
        with self.assertRaisesRegex(ValueError,"replacement not authorized"):install(self.args)
        self.assertEqual(self.target().read_bytes(),b"do not replace")

    def test_source_and_spec_gates(self):
        self.assertEqual(check(self.args),0);self.alter("sample_icon",status="approved")
        self.args.ids=["sample_icon"];self.args.apply=True
        (self.inbox/"sample_icon.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"source or reviewed"):install(self.args)
        self.assertFalse(self.target().exists())
        self.alter("sample_icon",target="art/final/changed.png")
        with self.assertRaisesRegex(ValueError,"registry changed"):install(self.args)

    def test_target_escape(self):
        self.alter("sample_icon",target="../outside.png")
        self.args.ids=["sample_icon"];self.assertEqual(check(self.args),0)
        self.alter("sample_icon",status="approved");self.args.apply=True
        with self.assertRaisesRegex(ValueError,"unsafe path"):install(self.args)
        self.assertFalse((self.root/"outside.png").exists())

    def test_integer_normalization_and_palette(self):
        p=self.inbox/"sample_icon.png";im=Image.open(p).convert("RGBA")
        im=im.resize((32,32),Image.Resampling.NEAREST);im.save(p)
        self.args.ids=["sample_icon"]
        self.assertEqual(check(self.args),1)
        self.args.replace_review=True;self.args.normalize_integer_scale=True
        self.assertEqual(check(self.args),0)
        with Image.open(self.review/"sample_icon.png") as got:self.assertEqual(got.size,(16,16))
        im.putpixel((9,9),(255,0,0,255));im.save(p)
        self.assertEqual(check(self.args),1)
        self.args.snap_palette=True;self.assertEqual(check(self.args),0)

    def test_sheet_and_key(self):
        self.args.ids=["sample_sheet"];self.assertEqual(check(self.args),0)
        with Image.open(self.review/"sample_sheet.png") as img:
            self.assertEqual(img.getpixel((0,0))[3],0)
        file=self.inbox/"sample_sheet.png";im=Image.open(file).convert("RGBA")
        im.paste((255,0,255,255),(16,0,32,16));im.save(file)
        self.args.replace_review=True;self.assertEqual(check(self.args),1)
        report=json.loads((self.review/"manifest.json").read_text())
        self.assertIn("empty frame",str(report["entries"]["sample_sheet"]["errors"]))

    def test_batch_no_partial_install_on_preflight_failure(self):
        self.assertEqual(check(self.args),0);self.alter("sample_icon",status="approved")
        self.args.ids=["sample_icon","sample_sheet"];self.args.apply=True
        with self.assertRaisesRegex(ValueError,"not approved"):install(self.args)
        self.assertFalse(self.target().exists())

if __name__=="__main__":unittest.main(verbosity=2)
