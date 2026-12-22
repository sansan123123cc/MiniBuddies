"""Check the local JS workshop validator without uploading a character or using a server."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.archive import export_archive, load_archive
from test_rig_controls import example


NODE = shutil.which("node")
WORKER = Path(__file__).resolve().parents[1] / "devkit" / "market_worker.js"
CHECK = """
import {readFileSync} from 'node:fs';
const src = readFileSync(process.argv[2], 'utf8') + '\\nexport { inspect };';
const module = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
const result = [];
for (const f of process.argv.slice(3)) {
  try {
    const data = await module.inspect(new Uint8Array(readFileSync(f)));
    result.push([data.kind, data.rig, data.compact]);
  } catch (error) {
    result.push(false);
  }
}
console.log(JSON.stringify(result));
"""


@unittest.skipUnless(NODE, "Node.js required to run workshop JS")
class WorkerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_workshop_agrees_on_rig_sections(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        project = example(root)
        project.compact_rig = True
        source = root / "original.mbpack"
        export_archive(project, source)
        with ZipFile(source) as z:
            entries = {n: z.read(n) for n in z.namelist()}
        header = json.loads(entries["rig/rig.json"])
        self.assertIn("controls", header["sections"])
        broken = {**header, "sections": header["sections"] + ["controls"]}
        files = []
        for i, edit in enumerate(({}, {"rig/controls.json": None},
                                  {"rig/rig.json": json.dumps(broken).encode()},
                                  {"rig/controls.json": b"[]"},
                                  {"rig/controls.json": b" " * (1024*1024 + 1)},
                                  {"rig/unregistered.json": b"{}"})):
            path = root / f"case{i}.mbpack"
            # Use uncompressed entries to also cover Node versions without deflate-raw.
            with ZipFile(path, "w") as out:
                for name, data in {**entries, **edit}.items():
                    if data is not None:
                        out.writestr(name, data)
            files.append(str(path))
            if i:
                with self.assertRaises(ValueError):
                    load_archive(path)
            else:
                self.assertEqual(load_archive(path).rig, project.rig)
        checker = root / "inspect.mjs"
        checker.write_text(CHECK, encoding="utf-8")
        completed = subprocess.run([NODE, str(checker), str(WORKER), *files],
                                   check=True, capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(completed.stdout),
                         [["character", True, True], False, False, False, False, False])
