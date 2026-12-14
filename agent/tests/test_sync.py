# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import http.server
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

from ekranis_agent.client import ApiClient
from ekranis_agent.sync import Syncer


def rel_for(data, ext=".png"):
    sha = hashlib.sha256(data).hexdigest()
    return sha, f"{sha[:2]}/{sha[2:4]}/{sha}{ext}"


class _Handler(http.server.BaseHTTPRequestHandler):
    files = {}

    def do_GET(self):  # noqa: N802
        sha = self.path.rsplit("/", 1)[-1]
        body = self.files.get(sha)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agent-test-"))
        self.nfs = self.tmp / "nfs"
        self.cache = self.tmp / "cache"
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.syncer = Syncer(self.cache, ApiClient(self.base, token="t"))
        _Handler.files = {}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def manifest(self, *items):
        return {
            "version": "v1",
            "sources": [{"type": "nfs", "path": str(self.nfs)}, {"type": "https", "url": self.base + "/media/"}],
            "schedule": [{"id": 1, "priority": 10, "days": "0123456", "items": list(items)}],
        }

    def put_nfs(self, rel, data):
        path = self.nfs / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def test_copies_from_nfs(self):
        data = b"hello from nfs"
        sha, rel = rel_for(data)
        self.put_nfs(rel, data)
        result = self.syncer.sync(self.manifest({"sha256": sha, "file": rel, "size": len(data)}))
        self.assertTrue(result.complete)
        self.assertEqual(result.sources, {"nfs": 1})
        self.assertEqual((self.cache / rel).read_bytes(), data)

    def test_falls_back_to_https_when_nfs_missing_or_corrupt(self):
        data = b"real content"
        sha, rel = rel_for(data)
        self.put_nfs(rel, b"corrupted!!")  # zła suma na NFS
        _Handler.files[sha] = data
        result = self.syncer.sync(self.manifest({"sha256": sha, "file": rel, "size": len(data)}))
        self.assertTrue(result.complete, result.errors)
        self.assertEqual(result.sources, {"https": 1})
        self.assertEqual((self.cache / rel).read_bytes(), data)
        self.assertFalse((self.cache / (rel + ".part")).exists())

    def test_missing_everywhere_reports_incomplete(self):
        sha, rel = rel_for(b"nowhere")
        result = self.syncer.sync(self.manifest({"sha256": sha, "file": rel}))
        self.assertFalse(result.complete)
        self.assertEqual(result.missing, [sha])
        self.assertEqual(len(result.errors), 2)

    def test_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            self.syncer.path_for("../../etc/passwd")

    def test_cleanup_keeps_referenced_and_removes_stale(self):
        keep_data, old_data = b"keep", b"old"
        keep_sha, keep_rel = rel_for(keep_data)
        _, old_rel = rel_for(old_data)
        for rel, data in ((keep_rel, keep_data), (old_rel, old_data)):
            path = self.cache / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            past = time.time() - 10 * 86400
            os.utime(path, (past, past))
        removed = self.syncer.cleanup([self.manifest({"sha256": keep_sha, "file": keep_rel})], retention_days=3)
        self.assertEqual(removed, 1)
        self.assertTrue((self.cache / keep_rel).exists())
        self.assertFalse((self.cache / old_rel).exists())


if __name__ == "__main__":
    unittest.main()
