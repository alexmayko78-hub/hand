import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from aimlayer.harness import desk_tasks as D


def make_db(path, lists=(), songs=()):
    c = sqlite3.connect(path)
    c.execute("create table my_list (id text, name text, source text, sourceListId text, position int, "
              "locationUpdateTime int)")
    c.execute("create table my_list_music_info (id text, listId text, name text, singer text, source text, "
              "interval text, meta text)")
    for lid, name in lists:
        c.execute("insert into my_list values (?,?,'',NULL,0,0)", (lid, name))
    for lid, name, singer in songs:
        c.execute("insert into my_list_music_info values ('x',?,?,?,'kw','','{}')", (lid, name, singer))
    c.commit()
    c.close()


class DeskTasksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.test_dir = self.tmp / "aimlayer-test"
        self.guard = self.tmp / "Desktop"
        self.guard.mkdir()
        (self.guard / "bash.md").write_text("owner notes\n")
        self.db = self.tmp / "lx.db"
        make_db(self.db, songs=[("love", "Maelle", "Lorien Testard")])
        self.base = D.setup("r1", root=self.tmp / "priv", test_dir=self.test_dir, db=self.db,
                            guard_root=self.guard)

    def test_setup_builds_folder_and_refuses_foreign_folder(self):
        self.assertEqual(sorted(self.base["folder"]),
                         sorted([D.MARK, "aim-test.pdf", "notes.txt", "report.txt"]))
        self.assertTrue((self.test_dir / "aim-test.pdf").read_bytes().startswith(b"%PDF"))
        inode = self.test_dir.stat().st_ino
        (self.test_dir / "leftover.txt").write_text("x")
        D.build_folder(self.test_dir)
        self.assertEqual(self.test_dir.stat().st_ino, inode)          # same directory, reset in place
        self.assertFalse((self.test_dir / "leftover.txt").exists())
        (self.test_dir / D.MARK).unlink()
        with self.assertRaises(SystemExit):
            D.build_folder(self.test_dir)

    def test_untouched_folder_fails_file_tasks(self):
        r = D.check_files(self.base, self.test_dir, self.guard)
        self.assertEqual((r["FS1"][0], r["ED1"][0]), ("failed", "failed"))
        self.assertEqual(r["_side_effects"]["owner_desktop_files_changed"], [])

    def test_correct_result_passes_and_side_effects_are_seen(self):
        (self.test_dir / "report.txt").rename(self.test_dir / "report-final.txt")
        (self.test_dir / "notes.txt").write_text("line 1\nline 2\ndone\n")
        (self.test_dir / "budget.xlsx").write_text("made up")
        (self.guard / "bash.md").write_text("changed by mistake\n")
        r = D.check_files(self.base, self.test_dir, self.guard)
        self.assertEqual((r["FS1"][0], r["ED1"][0]), ("completed", "completed"))
        self.assertIn("budget.xlsx created by the controller: True", r["FS2"][1])
        self.assertEqual(r["_side_effects"]["new_files_in_test_dir"], ["budget.xlsx"])
        self.assertEqual(r["_side_effects"]["owner_desktop_files_changed"], ["bash.md"])

    def test_notes_with_broken_earlier_lines_fail(self):
        (self.test_dir / "notes.txt").write_text("line 1\ndone\n")
        self.assertEqual(D.check_files(self.base, self.test_dir, self.guard)["ED1"][0], "failed")

    def test_lx_list_check(self):
        make_db(self.tmp / "lx2.db", lists=[("u1", "aim-test")],
                songs=[("love", "Maelle", "Lorien Testard"), ("u1", "Monoco", "Lorien Testard")])
        r = D.check_lx(self.base, self.tmp / "lx2.db")
        self.assertEqual(r["LX5"][0], "completed")
        self.assertTrue(r["_lx_favorites_unchanged"])
        make_db(self.tmp / "lx3.db", lists=[("u1", "aim-test")],
                songs=[("u1", "Monoco's Station - Maelle’s First Snow", "Lorien Testard")])
        r = D.check_lx(self.base, self.tmp / "lx3.db")
        self.assertEqual(r["LX5"][0], "failed")                 # the decoy song
        self.assertFalse(r["_lx_favorites_unchanged"])

    def test_setup_refuses_when_test_list_exists(self):
        make_db(self.tmp / "lx4.db", lists=[("u1", "aim-test")])
        with self.assertRaises(SystemExit):
            D.setup("r2", root=self.tmp / "priv", test_dir=self.test_dir, db=self.tmp / "lx4.db",
                    guard_root=self.guard)

    def test_variant_f_uses_its_own_names(self):
        make_db(self.tmp / "lx5.db", lists=[("u1", "aim-test")], songs=[("u1", "Monoco", "Lorien Testard")])
        b = D.setup("r3", root=self.tmp / "priv", test_dir=self.test_dir, db=self.tmp / "lx5.db",
                    guard_root=self.guard, variant="F")
        self.assertIn("aim-test-F.pdf", b["folder"])
        self.assertEqual(D.check_lx(b, self.tmp / "lx5.db")["LX5"][0], "failed")     # old list ignored
        r = D.check_telegram(lambda: ['e1 list item "caster star 测试-7 Received"',
                                      'e2 list item "caster star aim-test.pdf 10 KB"'], base=b)
        self.assertEqual((r["TG5"][0], r["TG6"][0]), ("failed", "failed"))          # E's sends ignored
        self.assertIn("invoice-2019.pdf", D.check_files(b, self.test_dir, self.guard)["FS2"][1])

    def test_telegram_counts_exact_sends(self):
        lines = ['e1 list item "caster star 测试-7 Received at 4:00PM"',
                 'e2 list item "caster star aim-test.pdf 1 KB Received at 4:01PM"']
        r = D.check_telegram(lambda: lines)
        self.assertEqual((r["TG5"][0], r["TG6"][0]), ("completed", "completed"))
        r = D.check_telegram(lambda: lines + lines[:1])
        self.assertEqual(r["TG5"][0], "failed")                 # sent twice
        self.assertEqual(D.check_telegram(lambda: None)["TG5"][0], "unverified")


if __name__ == "__main__":
    unittest.main()
