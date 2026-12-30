"""Application-owned Pythoine contract qualification (not Suite's own validator)."""
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mosayq_pad import APP_NAME,VERSION
ROOT=Path(__file__).resolve().parents[2]

class ContractTests(unittest.TestCase):
    def test_root_identity_and_structure(self):
        manifest=json.loads((ROOT/"suite-pythoine-component.json").read_text())
        self.assertEqual([p.name for p in ROOT.iterdir() if p.is_dir() and p.name!="__pycache__"],["mosayq_pad"])
        self.assertEqual([p.name for p in ROOT.glob("*.json")],["suite-pythoine-component.json"])
        self.assertEqual([p.name for p in ROOT.glob("*.py")],["main.py"])
        self.assertEqual(manifest["id"],"mosayq-pad")
        self.assertEqual(manifest["name"],APP_NAME)
        self.assertEqual(manifest["version"],VERSION)
        self.assertEqual(manifest["publisher_id"],"brunonlinespace")
        self.assertEqual(manifest["repository"],"https://github.com/pythoine/mosayq-pad")
        self.assertEqual(manifest["portable_command"],["main.py"])
        self.assertEqual(manifest["component_kind"],"extension")
        self.assertEqual(manifest["capabilities"],{"routing":False,"open":False,"create":False})
        self.assertEqual(manifest["extensions"],[])
        self.assertTrue((ROOT/"mosayq_pad/__init__.py").is_file())
        self.assertEqual((ROOT/"README.md").read_text().count(f"**Current release:** `{VERSION}`"),1)
        ast.parse((ROOT/"main.py").read_text())
        self.assertTrue((ROOT/"mosayq_pad/requirements.txt").is_file())
        self.assertFalse((ROOT/"requirements.txt").exists())
        self.assertEqual(list(ROOT.rglob("requirements.txt")),[ROOT/"mosayq_pad/requirements.txt"])
        self.assertFalse((ROOT/"pyproject.toml").exists())

    def test_canonical_version_without_site_packages_or_storage(self):
        with tempfile.TemporaryDirectory(prefix="mosayq path Café ") as directory:
            root=Path(directory)
            target=root/"not-created"
            env={**os.environ,"XDG_DATA_HOME":str(target),"PYTHONDONTWRITEBYTECODE":"1"}
            r=subprocess.run([sys.executable,"-S",str(ROOT/"main.py"),"--version"],
                             cwd=root,env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(r.stdout.strip(),f"{APP_NAME} {VERSION}")
            self.assertFalse(target.exists())

    def test_gpl_and_icon(self):
        manifest=json.loads((ROOT/"suite-pythoine-component.json").read_text())
        digest=hashlib.sha256(" ".join((ROOT/"LICENSE").read_text().split()).encode()).hexdigest()
        self.assertEqual(digest,"972a178adadacfbdddec346b16d45fd4ed9937ec5e4a5bb46d8685ba4e73a0b1")
        icon=ROOT/manifest["icon"]
        self.assertTrue(icon.is_file())
        self.assertEqual(icon.read_bytes()[:8],b"\x89PNG\r\n\x1a\n")
        try:
            from mosayq_pad.qt import QtGui as G
        except ImportError:
            self.skipTest("No Qt binding to decode image")
        png=G.QImage(str(icon))
        webp=G.QImage(str(ROOT/"mosayq_pad/assets/mosayq-pad.webp"))
        self.assertFalse(png.isNull())
        self.assertFalse(webp.isNull())
        self.assertTrue(png.hasAlphaChannel())
        self.assertEqual(png,webp)

    def test_manifest_complete_if_present(self):
        path=ROOT/"mosayq_pad/SOURCE_MANIFEST.sha256"
        self.assertTrue(path.is_file())
        observed={}
        for line in path.read_text().splitlines():
            digest,name=line.split("  ",1)
            self.assertNotIn(name,observed)
            observed[name]=digest
        expected={p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in ROOT.rglob("*") if p.is_file() and p!=path
                  and "__pycache__" not in p.parts and p.suffix not in (".pyc",".pyo")}
        self.assertEqual(observed,expected)
