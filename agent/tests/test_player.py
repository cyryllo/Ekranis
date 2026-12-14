# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import http.server
import json
import threading
import unittest

from ekranis_agent.client import ApiClient
from ekranis_agent.player import MpvError, Player, PlayerUnavailable, item_options


class FakeIPC:
    def __init__(self, fail_window=False, version="mpv 0.35.1"):
        self.calls = []
        self.fail_window = fail_window
        self.version = version

    def call(self, *args):
        self.calls.append(args)
        if args[0] == "screenshot-to-file" and args[2] == "window" and self.fail_window:
            raise MpvError("screenshot-to-file: error running command")
        return None

    def set(self, name, value):
        self.calls.append(("set", name, value))

    def get(self, name):
        if name == "mpv-version":
            return self.version
        return None


class PlayerTests(unittest.TestCase):
    def make(self, **kw):
        player = Player("/nie/ma/gniazda")
        player.ipc = FakeIPC(**kw)
        return player

    def test_screenshot_window_mode(self):
        player = self.make()
        player.screenshot("/tmp/s.jpg")
        self.assertIn(("screenshot-to-file", "/tmp/s.jpg", "window"), player.ipc.calls)
        self.assertIn(("set", "screenshot-format", "jpg"), player.ipc.calls)

    def test_screenshot_falls_back_to_video(self):
        player = self.make(fail_window=True)
        player.screenshot("/tmp/s.jpg")
        self.assertEqual(player.ipc.calls[-1], ("screenshot-to-file", "/tmp/s.jpg", "video"))

    def test_screenshot_disabled_player(self):
        player = self.make()
        player.enabled = False
        with self.assertRaises(PlayerUnavailable):
            player.screenshot("/tmp/s.jpg")

    def test_loadfile_arguments_depend_on_mpv_version(self):
        old = self.make(version="mpv 0.35.1")
        old.apply([("/c/a.png", "image-display-duration=10")], rotation=90)
        self.assertIn(("loadfile", "/c/a.png", "replace", "image-display-duration=10,video-rotate=90"), old.ipc.calls)
        self.assertIn(("set", "video-rotate", 90), old.ipc.calls)
        new = self.make(version="mpv 0.38.0")
        new.apply([("/c/a.png", "image-display-duration=10")])
        self.assertIn(("loadfile", "/c/a.png", "replace", -1, "image-display-duration=10,video-rotate=0"), new.ipc.calls)

    def test_rotation_is_set_per_file(self):
        """mpv z --reset-on-next-file=all gubi globalne video-rotate przy następnym pliku (błąd z testu na Pi)."""
        player = self.make(version="mpv 0.40.0")
        player.apply([("/c/a.png", ""), ("/c/b.mp4", "")], rotation=270)
        loads = [c for c in player.ipc.calls if c[0] == "loadfile"]
        self.assertEqual(loads, [("loadfile", "/c/a.png", "replace", -1, "video-rotate=270"),
                                 ("loadfile", "/c/b.mp4", "append", -1, "video-rotate=270")])
        # Powrót do 0 też per plik: inaczej mpv wraca do obrotu zapamiętanego przy starcie.
        unrotated = self.make(version="mpv 0.40.0")
        unrotated.apply([("/c/a.png", "")])
        self.assertIn(("loadfile", "/c/a.png", "replace", -1, "video-rotate=0"), unrotated.ipc.calls)

    def test_apply_is_idempotent(self):
        player = self.make()
        entries = [("/c/a.mp4", "")]
        self.assertTrue(player.apply(entries))
        self.assertFalse(player.apply(entries))
        self.assertTrue(player.apply(entries, force=True))

    def test_status_image_without_time_pos_is_playing(self):
        """mpv przy obrazie nie ma time-pos (property unavailable): to granie, nie awaria."""
        player = self.make()

        def get(name):
            if name == "idle-active":
                return False
            if name == "path":
                return "/var/lib/ekranis/cache/ab/cd/x.png"
            raise MpvError("get_property: property unavailable")

        player.ipc.get = get
        self.assertEqual(player.status()["state"], "playing")
        self.assertEqual(player.status()["file"], "x.png")

    def test_repeated_image_is_not_frozen(self):
        """Ten sam obraz w dwóch raportach (pozycja 0.0 w mpv 0.40) to nie zamrożenie; stojący film tak."""
        player = self.make()
        current = {"path": "/c/ab/f44c.png", "time-pos": 0.0}
        player.ipc.get = lambda name: False if name == "idle-active" else current.get(name)
        player.status()
        self.assertIsNone(player.status()["position_advancing"])
        current.update({"path": "/c/cd/e5e7.mp4", "time-pos": 12.5})
        player.status()
        self.assertIs(player.status()["position_advancing"], False)
        current["time-pos"] = 13.1
        self.assertIs(player.status()["position_advancing"], True)

    def test_status_unavailable_when_mpv_does_not_answer(self):
        player = self.make()

        def get(name):
            raise PlayerUnavailable("mpv nie nasłuchuje")

        player.ipc.get = get
        self.assertEqual(player.status()["state"], "unavailable")

    def test_item_options(self):
        self.assertEqual(item_options({"kind": "image", "duration": 15}), "image-display-duration=15")
        self.assertEqual(item_options({"kind": "video", "duration": None}), "")


class _Recorder(http.server.BaseHTTPRequestHandler):
    received = {}

    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _Recorder.received = {"path": self.path, "type": self.headers["Content-Type"],
                              "auth": self.headers.get("Authorization"), "body": body}
        payload = json.dumps({"brightness": 42}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


class ClientBinaryTests(unittest.TestCase):
    def test_post_binary(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            client = ApiClient(base, token="sekret")
            answer = client.post_binary("/api/v1/devices/me/screenshot", b"\xff\xd8\xffJPEG", "image/jpeg")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(answer, {"brightness": 42})
        self.assertEqual(_Recorder.received["type"], "image/jpeg")
        self.assertEqual(_Recorder.received["auth"], "Bearer sekret")
        self.assertEqual(_Recorder.received["body"], b"\xff\xd8\xffJPEG")


if __name__ == "__main__":
    unittest.main()
