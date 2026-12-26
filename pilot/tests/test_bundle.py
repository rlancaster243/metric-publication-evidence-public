import shutil
import tempfile
import unittest
from pathlib import Path

from pilot.bundle import BundleError, bundle_hash_of, verify
from pilot.canonical import sha256_bytes
from pilot.tests.test_generator import GeneratedCases, tree


class BundleTests(GeneratedCases):
    def test_verify_fresh_bundles(self):
        for r in self.results:
            self.assertEqual(verify(r.bundle_dir), r.bundle_sha256)
            self.assertEqual(bundle_hash_of(r.bundle_dir), r.bundle_sha256)

    def test_hash_file_format(self):
        r = self.results[0]
        lines = (r.bundle_dir / "bundle.sha256").read_bytes().decode("utf-8").split("\n")
        self.assertEqual(lines[-1], "")
        body, final = lines[:-2], lines[-2]
        paths = [line.split("  ", 1)[1] for line in body]
        self.assertEqual(paths, sorted(paths))
        self.assertNotIn("bundle.sha256", paths)
        self.assertEqual(sorted(paths), sorted(p for p in tree(r.bundle_dir) if p != "bundle.sha256"))
        digest = sha256_bytes("".join(line + "\n" for line in body).encode("utf-8"))
        self.assertEqual(final, f"bundle {digest}")

    def test_one_flipped_byte_in_any_file_fails(self):
        r = self.results[0]
        with tempfile.TemporaryDirectory() as tmp:
            for rel in sorted(tree(r.bundle_dir)):
                copy = Path(tmp) / rel.replace("/", "_")
                shutil.copytree(r.bundle_dir, copy)
                target = copy / rel
                data = bytearray(target.read_bytes())
                self.assertTrue(data, rel)
                data[len(data) // 2] ^= 0x01
                target.write_bytes(bytes(data))
                with self.assertRaises(BundleError, msg=rel):
                    verify(copy)

    def test_added_or_removed_file_fails(self):
        r = self.results[0]
        with tempfile.TemporaryDirectory() as tmp:
            added = Path(tmp) / "added"
            shutil.copytree(r.bundle_dir, added)
            (added / "extra.txt").write_bytes(b"x")
            with self.assertRaises(BundleError):
                verify(added)
            removed = Path(tmp) / "removed"
            shutil.copytree(r.bundle_dir, removed)
            (removed / "contract.md").unlink()
            with self.assertRaises(BundleError):
                verify(removed)


if __name__ == "__main__":
    unittest.main()
