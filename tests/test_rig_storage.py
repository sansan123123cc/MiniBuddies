"""Large authoring documents keep the same reference rules in both archive formats."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.archive import export_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.rig_document import (
    RIG_FILE, ROOT_LIMIT, SECTION_LIMIT, check_sizes, encode, read_document, serialized,
)
from minibuddies.behaviors.engine import load_program
from test_rig_limits import full_project


class RigStorageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_small_keeps_exact_legacy_payload(self):
        header = dict(source=dict(version=1, bones=[], clips=[]), baked=[0], auto_cover=False)
        files = serialized(header)
        self.assertEqual(files, {RIG_FILE: (json.dumps(header, separators=(",", ":")) + "\n").encode()})
        self.assertEqual(read_document(files.__getitem__), header)

    def test_large_character_standalone_and_compact(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        project = full_project(folder)
        project.rig["clips"][0]["ticks"] = 1050
        project.rig["clips"][0]["tracks"]["b3"] = [
            dict(at=i, angle=i % 4, x=24, y=0, scale=100) for i in range(1000)]
        self.assertGreater(len(encode(project.rig)), ROOT_LIMIT)
        for compact in (False, True):
            project.compact_rig = compact
            path = folder / "multi.mbpack"
            export_archive(project, path)
            with ZipFile(path) as z:
                self.assertIn("rig/clips.json", z.namelist())
                self.assertLess(len(z.read(RIG_FILE)), ROOT_LIMIT)
            saved = load_archive(path)
            self.assertEqual(project.rig, saved.rig)
            dest, info = install_project(saved, folder / str(compact), set())
            record = sprite_record(dest / "character", info["name"])
            self.assertTrue(load_program(record).sample("idle", .4).bounds)
            (dest / "rig" / "clips.json").write_bytes(b"[]")
            with self.assertRaises(ValueError):
                load_program(record)

    def test_reject_orphans_missing_duplicate_oversize_and_paths(self):
        for sections in (["../a"], ["clips", "clips"], [0], None, ["clips"], ["bones"]):
            data = {RIG_FILE: encode(dict(source={"bones": []}, sections=sections))}
            with self.assertRaises(ValueError):
                read_document(data.__getitem__)
        with self.assertRaises(ValueError):
            read_document({RIG_FILE: b'{"source":{}}'}.__getitem__, {"rig/clips.json": 2})
        with self.assertRaises(ValueError):
            check_sizes({"rig/bones.json": SECTION_LIMIT + 1})
        with self.assertRaises(ValueError):
            check_sizes({"rig/clips.json": SECTION_LIMIT, "rig/bones.json": SECTION_LIMIT, RIG_FILE: 1})
        with self.assertRaises(ValueError):
            check_sizes({RIG_FILE: ROOT_LIMIT + 1})
