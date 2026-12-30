"""python3 -m unittest discover tests      Uses made-up folders and a made-up Docker. Nothing on your computer is changed."""
import http.client, json, os, pathlib, sys, tempfile, threading, time, unittest
T = pathlib.Path(tempfile.mkdtemp(prefix="dash-"))
os.environ.update(DASHBOARD_DATA=str(T / "data"), DASHBOARD_SETTINGS=str(T / "settings.ini"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import dashboard as d


def box(name, state="running", status="Up 3 days"):
    c = {"name": name, "image": "x", "group": "", "state": state, "status": status}
    return {**c, "level": d.level(c)}


def look(*cs, docker="running", drives=(), backup=None, failed=()):
    return {"docker": docker, "containers": list(cs), "drives": list(drives), "backup": backup, "failed": list(failed)}


class Watching(unittest.TestCase):
    def setUp(self):
        for f in ("watcher.json", "events.json"):
            (T / "data" / f).unlink(missing_ok=True)
        self.w = d.Watcher()

    def judge(self, seen, later=0, ignore=()):
        self.w.first = {k: v - later for k, v in self.w.first.items()}
        self.w.judge(seen, set(ignore), d.settings())
        return self.w.slow["problems"]

    def said(self):
        return [e["text"] for e in self.w.events]

    def test_says_it_once_and_once_more_when_fixed(self):
        down = lambda: look(box("films", "exited", "Exited (1) 1 minute ago"))
        self.judge(look(box("films")))
        self.assertEqual(self.judge(down()), ["films is down"])
        self.assertEqual(self.said(), [])                       # a short restart is not a problem
        self.judge(down(), later=100); self.judge(down(), later=100)
        self.judge(look(box("films")))
        self.assertEqual(self.said(), ["films is down", "Fixed: films is down"])

    def test_a_job_that_is_done_is_no_problem(self):
        self.assertEqual(self.judge(look(box("setup", "exited", "Exited (0) 2 days ago"))), [])
        self.assertEqual(self.w.slow["containers"][0]["level"], "idle")

    def test_an_app_that_ran_and_stopped_is_a_problem_even_without_an_error(self):
        self.judge(look(box("films")))
        self.assertEqual(self.judge(look(box("films", "exited", "Exited (0) 1 minute ago"))), ["films is down"])

    def test_may_be_stopped(self):
        self.assertEqual(self.judge(look(box("old", "exited", "Exited (1) 1 day ago")), ignore=["old"]), [])

    def test_a_docker_that_hangs_says_nothing_about_the_apps(self):
        self.judge(look(box("films", "exited", "Exited (1) 1 minute ago"))); self.judge(look(box("films", "exited", "Exited (1) 1 minute ago")), later=100)
        self.assertIn("Docker doesn't answer", self.judge(look(docker="hangs")))
        self.assertEqual(self.said(), ["films is down"])        # not "fixed", because nobody can know

    def test_starting_is_fine_unhealthy_is_not(self):
        self.assertEqual(self.judge(look(box("a", status="Up 9 seconds (health: starting)"))), [])
        self.assertEqual(self.judge(look(box("a", status="Up 3 hours (unhealthy)"), box("b", "restarting", "Restarting (1) 4 seconds ago"))), ["a is unhealthy", "b keeps restarting"])

    def test_drives_backup_and_services(self):
        self.assertEqual(self.judge(look(drives=[{"name": "A", "mounted": False}, {"name": "B", "mounted": True, "total": 100, "free": 4}], backup={"state": "bad", "text": "There is no backup yet."}, failed=["x.service"])),
                         ["The drive A is missing", "The drive B is almost full", "There is no backup yet", "The service x.service has failed"])

    def test_telegram_gets_the_message_and_the_log_not_the_key(self):
        import contextlib, io
        from unittest import mock
        sent, log = [], io.StringIO()
        def fake(url, body, timeout):
            sent.append((url, body))
            if len(sent) == 1:
                raise OSError("no internet")
            return io.BytesIO()
        with mock.patch.object(d.urllib.request, "urlopen", fake), mock.patch.object(d.time, "sleep"), contextlib.redirect_stderr(log):
            self.w.send("SECRET", "5", "⚠️ films is down")
        self.assertEqual((len(sent), sent[1][0]), (2, "https://api.telegram.org/botSECRET/sendMessage"))
        self.assertNotIn("SECRET", log.getvalue())

    def test_remembers_after_a_restart(self):
        down = lambda: look(box("films", "exited", "Exited (1) 1 minute ago"))
        self.judge(down()); self.judge(down(), later=100)
        self.w = d.Watcher(); self.judge(down()); self.judge(down(), later=100)
        self.assertEqual(self.said(), ["films is down"])


class Docker(unittest.TestCase):
    def docker(self, script):
        (T / "bin").mkdir(exist_ok=True); f = T / "bin/docker"; f.write_text("#!/bin/sh\n" + script); f.chmod(0o755)
        old = os.environ["PATH"]; os.environ["PATH"] = f"{T}/bin:{old}"
        try:
            return d.containers()
        finally:
            os.environ["PATH"] = old

    def test_reads_the_list(self):
        line = json.dumps({"Names": "photos_server", "Image": "x", "State": "running", "Status": "Up 2 hours (healthy)", "Labels": "a=b,com.docker.compose.project=photos,c=d"})
        state, cs = self.docker(f"echo '{line}'")
        self.assertEqual((state, cs[0]["group"], cs[0]["level"]), ("running", "photos", "ok"))

    def test_off_and_no_permission(self):
        self.assertEqual(self.docker("echo 'Cannot connect to the Docker daemon' >&2; exit 1")[0], "off")
        self.assertEqual(self.docker("echo 'permission denied while trying to connect' >&2; exit 1")[0], "no permission")


class Space(unittest.TestCase):
    def test_counts_a_file_with_two_names_once(self):
        a = T / "space/a"; b = T / "space/b"; a.mkdir(parents=True); b.mkdir()
        (a / "film").write_bytes(b"x" * 400000); os.link(a / "film", b / "same"); (b / "own").write_bytes(b"x" * 100000); os.symlink("/", b / "way-out")
        seen = set(); one, two = d.measure(str(a), seen)[0], d.measure(str(b), seen)[0]
        self.assertTrue(400000 <= one < 420000 and 100000 <= two < 120000, (one, two))

    def test_how_long_there_is_room(self):
        day = 86400; now = time.time(); h = lambda ago, used: {"day": str(ago), "t": now - ago * day, "used": {"A": used}, "groups": {"Films": used}}
        s = {"at": now, "groups": [{"name": "Films", "bytes": 300e9}], "history": [h(20, 100e9), h(6, 250e9), h(0, 300e9)]}
        out = d.storage(s, [{"name": "A", "mounted": True, "total": 1e12, "used": 300e9, "free": 700e9}], False)
        self.assertEqual((out["drives"][0]["left"], out["groups"][0]["week"]), (70, 50e9))
        s["history"] = s["history"][-1:]
        self.assertIsNone(d.storage(s, [{"name": "A", "mounted": True, "total": 1e12, "used": 300e9, "free": 700e9}], False)["drives"][0]["left"])

    def test_the_backup(self):
        f = T / "backups"; f.mkdir(); c = d.settings(); c["backup"].update(folder=str(f), files="s-*.gz", hours="30")
        self.assertEqual(d.backup(c)["text"], "There is no backup yet.")
        gone = d.settings(); gone["backup"]["folder"] = "/not/here"; self.assertEqual(d.backup(gone)["text"], "The backup folder isn't there.")
        (f / "s-1.gz").write_bytes(b"x"); (f / "other").write_bytes(b"x")
        self.assertEqual((d.backup(c)["state"], d.backup(c)["count"]), ("ok", 1))
        os.utime(f / "s-1.gz", (time.time() - 2 * 86400,) * 2)
        self.assertEqual(d.backup(c)["state"], "bad")


class Safe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        salt = b"0" * 16; d.remember("password.json", {"salt": salt.hex(), "hash": d.scramble("correct horse", salt)})
        w = d.Watcher(); w.slow = {"docker": "running", "containers": [box("films")], "drives": [], "problems": []}
        d.Page.watcher, d.Page.demo = w, False
        cls.s = d.http.server.ThreadingHTTPServer(("127.0.0.1", 0), d.Page); threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown(); cls.s.server_close()

    def setUp(self):
        d.Page.door = d.Door()

    def go(self, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"X-Dashboard": "1", **head} if body is not None else head)
        r = c.getresponse(); t = r.read(); c.close(); return r.status, r.headers, t

    def login(self):
        s, h, _ = self.go("/api/login", {"password": "correct horse"}); self.assertEqual(s, 200)
        self.assertIn("HttpOnly; SameSite=Strict", h["Set-Cookie"]); return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def test_nothing_without_the_password(self):
        for p in ("/api/overview", "/api/storage", "/api/logs?name=films", "/api/usage?name=films", "/api/manual", "/api/about"):
            self.assertEqual(self.go(p)[0], 401, p)
            self.assertEqual(self.go(p, Cookie="dashboard=made-up")[0], 401, p)
        for p in ("/api/do", "/api/count", "/api/logout"):
            self.assertEqual(self.go(p, {"what": "reboot", "password": "correct horse"})[0], 401, p)

    def test_no_other_files(self):
        for p in ("/data/password.json", "/settings.ini", "/../settings.ini", "/%2e%2e/dashboard.py", "/page/../dashboard.py"):
            self.assertEqual(self.go(p)[0], 404, p)

    def test_buttons_ask_again(self):
        me = self.login()
        self.assertEqual(self.go("/api/overview", **me)[0], 200)
        self.assertEqual(self.go("/api/do", {"what": "restart", "name": "films"}, **me)[0], 403)
        self.assertEqual(self.go("/api/do", {"what": "restart", "name": "films", "password": "wrong"}, **me)[0], 403)

    def test_only_what_it_knows(self):
        w = d.Page.watcher
        for what, name in (("restart", "nobody"), ("restart", "--help"), ("restart", "films; ls"), ("delete", "films"), ("rm", "")):
            self.assertFalse(w.do(what, name)["ok"])
        self.assertEqual(self.go("/api/logs?name=--help", **self.login())[0], 404)

    def test_another_website_cannot_press_the_buttons(self):
        me = self.login()
        self.assertEqual(self.go("/api/do", {"what": "reboot", "password": "correct horse"}, **{**me, "X-Dashboard": ""})[0], 400)

    def test_ten_wrong_passwords(self):
        got = []; ask = lambda: got.append(json.loads(self.go("/api/login", {"password": "wrong"})[2])["msg"])
        many = [threading.Thread(target=ask) for _ in range(14)]; [t.start() for t in many]; [t.join() for t in many]
        self.assertEqual(sum(m == "Wrong password." for m in got), 10)
        self.assertEqual(self.go("/api/login", {"password": "correct horse"})[0], 403)

    def test_logging_out(self):
        me = self.login(); self.go("/api/logout", {}, **me)
        self.assertEqual(self.go("/api/overview", **me)[0], 401)

    def test_only_the_owner_can_read_the_data(self):
        self.assertEqual((T / "data").stat().st_mode & 0o777, 0o700)
        self.assertEqual((T / "data/password.json").stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
