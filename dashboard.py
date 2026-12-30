#!/usr/bin/env python3
"""A dashboard for one home server. It runs on the computer itself, not in Docker, so it still works when Docker doesn't.

  python3 dashboard.py               start it
  python3 dashboard.py --password    choose the password
  python3 dashboard.py --demo        look around in a made-up server, nothing real is read or changed

Needs only Python 3.10 or newer. Settings are in settings.ini, what it remembers is in the folder data.
"""
import argparse, collections, configparser, getpass, glob, hashlib, hmac, http.server, json, os, platform, re
import secrets, shutil, subprocess, sys, threading, time, urllib.parse, urllib.request
from pathlib import Path

VERSION = "1.0.0"
HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DASHBOARD_DATA", HERE / "data"))
SETTINGS = Path(os.environ.get("DASHBOARD_SETTINGS", HERE / "settings.ini"))
WAIT = 90                     # a problem has to last this many seconds before it counts: a restart is not a problem
LOGIN_DAYS = 30


# ── settings and memory ──────────────────────────────────────────────────────────────────────────────────────────
def settings():
    c = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    c.optionxform = str       # keep capital letters: the names are shown on the page
    c.read(SETTINGS, encoding="utf-8")
    for part in ("dashboard", "drives", "storage", "backup", "links", "telegram"):
        if not c.has_section(part):
            c.add_section(part)
    return c


def words(text):
    return [w.strip() for w in (text or "").split(",") if w.strip()]


def remember(name, value):
    """Writes next to the old file first, so a power cut can't leave half a file."""
    DATA.mkdir(mode=0o700, exist_ok=True)
    new = DATA / (name + ".new")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(new, DATA / name)


def recall(name, other):
    try:
        value = json.loads((DATA / name).read_text(encoding="utf-8"))
        return value if isinstance(value, type(other)) else other
    except (OSError, ValueError):
        return other


def run(*what, timeout=15):
    """(worked, text). Never waits forever and never goes through a shell."""
    try:
        r = subprocess.run(what, capture_output=True, text=True, errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout)
    except subprocess.TimeoutExpired:
        return False, "no answer"
    except OSError:
        return False, "not there"


def read(path, other=""):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return other


# ── the computer itself ──────────────────────────────────────────────────────────────────────────────────────────
class Processor:
    """How busy the processor was since the last look."""
    def __init__(self):
        self.last = None

    def now(self):
        n = [int(x) for x in read("/proc/stat", "cpu 0 0 0 0 0").splitlines()[0].split()[1:9]]
        idle, total = n[3] + (n[4] if len(n) > 4 else 0), sum(n)
        before, self.last = self.last, (idle, total)
        if not before or total <= before[1]:
            return 0.0
        return max(0.0, 100 * (1 - (idle - before[0]) / (total - before[1])))


def memory():
    m = {k: int(v.split()[0]) * 1024 for k, v in (x.split(":", 1) for x in read("/proc/meminfo").splitlines() if ":" in x)}
    total = m.get("MemTotal", 0)
    return {"ram_total": total, "ram_used": total - m.get("MemAvailable", 0),
            "swap_total": m.get("SwapTotal", 0), "swap_used": m.get("SwapTotal", 0) - m.get("SwapFree", 0)}


def temperatures():
    names = {"k10temp": "Processor", "coretemp": "Processor", "zenpower": "Processor", "cpu_thermal": "Processor", "nvme": "SSD", "drivetemp": "Drive"}
    found = collections.defaultdict(list)
    for chip in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = names.get(read(chip + "/name"))
        t = read(chip + "/temp1_input")
        if name and t.lstrip("-").isdigit():
            found[name].append(int(t) / 1000)
    out = {}
    for name, all_ in found.items():
        if name == "Processor":
            out[name] = max(all_)
        else:
            out.update({name + (f" {i}" if len(all_) > 1 else ""): t for i, t in enumerate(all_, 1)})
    return out


def graphics():
    """NVIDIA through its own tool, AMD through Linux. No card, or an unknown one: nothing."""
    if shutil.which("nvidia-smi"):
        ok, t = run("nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits", timeout=8)
        n = re.findall(r"[\d.]+", t.splitlines()[0]) if ok and t.strip() else []
        if len(n) == 4:
            return {"busy": float(n[0]), "used": float(n[1]) * 2**20, "total": float(n[2]) * 2**20, "temp": float(n[3])}
    for d in glob.glob("/sys/class/drm/card*/device"):
        busy, total = read(d + "/gpu_busy_percent"), read(d + "/mem_info_vram_total")
        if busy.isdigit() and total.isdigit():
            return {"busy": float(busy), "used": float(read(d + "/mem_info_vram_used", "0")), "total": float(total), "temp": None}
    return None


def drives(conf):
    """The ones in the settings. Without any: the system drive and every real drive that is connected."""
    named = dict(conf["drives"])
    if not named:
        named, seen = {"System": "/"}, {os.stat("/").st_dev}
        for line in read("/proc/mounts").splitlines():
            dev, where = line.split()[:2]
            where = where.encode().decode("unicode_escape", "replace")
            if dev.startswith("/dev/") and "/loop" not in dev and not where.startswith(("/boot", "/snap", "/var/", "/run/")):
                try:
                    number = os.stat(where).st_dev
                except OSError:
                    continue
                if number not in seen:
                    seen.add(number)
                    named[os.path.basename(where) or where] = where
    out = []
    for name, where in named.items():
        d = {"name": name, "path": where, "mounted": where == "/" or os.path.ismount(where)}
        if d["mounted"]:
            try:
                s = os.statvfs(where)
                d.update(total=s.f_blocks * s.f_frsize, free=s.f_bavail * s.f_frsize, used=(s.f_blocks - s.f_bfree) * s.f_frsize)
            except OSError:
                d["mounted"] = False
        out.append(d)
    return out


def backup(conf):
    """The newest file in the backup folder: how old, how big, and whether it's too old."""
    folder = conf["backup"].get("folder", "")
    if not folder:
        return None
    limit = float(conf["backup"].get("hours", "") or 30)
    if not os.path.isdir(folder):
        return {"state": "bad", "text": "The backup folder isn't there.", "count": 0}
    try:
        files = [p for p in Path(folder).glob(conf["backup"].get("files", "") or "*") if p.is_file()]
        newest = max(files, key=lambda p: p.stat().st_mtime, default=None)
    except OSError:
        return {"state": "bad", "text": "The backup folder can't be opened.", "count": 0}
    if not newest:
        return {"state": "bad", "text": "There is no backup yet.", "count": 0}
    s = newest.stat()
    b = {"at": s.st_mtime, "size": s.st_size, "count": len(files), "file": newest.name, "state": "ok", "text": ""}
    if time.time() - s.st_mtime > limit * 3600:
        b.update(state="bad", text=f"The last backup is older than {limit:g} hours.")
    elif s.st_size == 0:
        b.update(state="bad", text="The last backup is empty.")
    return b


# ── the containers ───────────────────────────────────────────────────────────────────────────────────────────────
def level(c):
    if c["state"] == "running":
        return "warn" if "(unhealthy)" in c["status"] or "health: starting" in c["status"] else "ok"
    return "warn" if c["state"] in ("restarting", "paused") else "down"


def containers():
    """(what Docker is doing, list). Docker can be off, gone, or so busy that it hangs: the page goes on without it."""
    ok, text = run("docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}", timeout=12)
    if not ok:
        return ("missing" if text == "not there" else "hangs" if text == "no answer" else "no permission" if "permission denied" in text.lower() else "off"), []
    out = []
    for line in text.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        group = re.search(r"(?:^|,)com\.docker\.compose\.project=([^,]*)", d.get("Labels", ""))
        c = {"name": d["Names"].split(",")[0], "image": d["Image"], "state": d["State"], "status": d["Status"], "group": group[1] if group else ""}
        c["level"] = level(c)
        out.append(c)
    return "running", sorted(out, key=lambda c: (c["group"] or c["name"], c["name"]))


# ── what takes the space ─────────────────────────────────────────────────────────────────────────────────────────
def folders(conf, drive_list):
    """The groups in the settings. Without any: every folder at the top of every data drive."""
    if conf["storage"]:
        return {name: words(where) for name, where in conf["storage"].items()}
    out = {}
    for d in drive_list:
        if d["mounted"] and d["path"] != "/":
            try:
                for e in sorted(os.scandir(d["path"]), key=lambda e: e.name):
                    if e.is_dir(follow_symlinks=False) and e.name != "lost+found" and not e.name.startswith("."):
                        out.setdefault(e.name, []).append(e.path)
            except OSError:
                pass
    return out


def measure(top, seen):
    """(bytes, folders that couldn't be opened). A file with two names counts once, other drives aren't entered."""
    total, closed, todo = 0, 0, [top]
    try:
        drive = os.stat(top).st_dev
    except OSError:
        return 0, 1
    while todo:
        try:
            with os.scandir(todo.pop()) as inside:
                for e in inside:
                    try:
                        s = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if s.st_dev != drive:
                        continue
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
                    elif s.st_nlink == 1 or (s.st_dev, s.st_ino) not in seen:
                        if s.st_nlink > 1:
                            seen.add((s.st_dev, s.st_ino))
                        total += s.st_blocks * 512
        except OSError:
            closed += 1
    return total, closed


def count(conf):
    """Counts everything once. Only looks. Keeps one line per day, to see how fast the drives fill up."""
    os.nice(19)
    d, seen, groups, closed = drives(conf), set(), [], 0
    for name, where in folders(conf, d).items():
        size = 0
        for w in where:
            a, b = measure(w, seen)
            size, closed = size + a, closed + b
        groups.append({"name": name, "bytes": size})
    old = recall("storage.json", {})
    today = time.strftime("%Y-%m-%d")
    history = [h for h in old.get("history", []) if h["day"] != today][-59:]
    history.append({"day": today, "t": time.time(), "used": {x["name"]: x["used"] for x in d if x["mounted"]}, "groups": {g["name"]: g["bytes"] for g in groups}})
    remember("storage.json", {"at": time.time(), "groups": sorted(groups, key=lambda g: -g["bytes"]), "closed": closed, "history": history})


def storage(s, drive_list, running):
    """What the storage page shows: the groups, what came in this week, and how long each drive has room."""
    out = {"running": running, "at": s.get("at"), "closed": s.get("closed", 0), "groups": [], "drives": []}
    history = s.get("history", [])
    now = history[-1] if history else None

    def since(days):
        """The oldest count that is no older than this, if it lies far enough back to say something."""
        fit = [h for h in history[:-1] if now["t"] - h["t"] <= (days + .5) * 86400] if now else []
        return fit[0] if fit and now["t"] - fit[0]["t"] >= 2.5 * 86400 else None
    week, month = since(7), since(28)
    for g in s.get("groups", []):
        before = week and week["groups"].get(g["name"])
        out["groups"].append({**g, "week": g["bytes"] - before if before is not None else None})
    for d in drive_list:
        d = dict(d, left=None)
        before = month and month["used"].get(d["name"])
        if d["mounted"] and before is not None and d["name"] in now["used"]:
            days = (now["t"] - month["t"]) / 86400
            a_day = (now["used"][d["name"]] - before) / days
            d["left"] = round(d["free"] / a_day) if a_day > 1e8 else -1          # -1: hardly grows
        out["drives"].append(d)
    return out


# ── the watcher ──────────────────────────────────────────────────────────────────────────────────────────────────
class Watcher:
    """Looks at everything again and again, in its own threads, so a page never has to wait for a busy Docker."""
    def __init__(self):
        self.lock, self.cpu = threading.Lock(), Processor()
        self.live, self.slow, self.viewed, self.counting = {}, {}, 0.0, None
        self.events = recall("events.json", [])
        self.memory = recall("watcher.json", {})
        self.seen_running = set(self.memory.get("running", []))
        self.told = dict(self.memory.get("told", {}))
        self.first = {}

    def start(self):
        for job in (self.fast_loop, self.slow_loop, self.count_loop):
            threading.Thread(target=self.keep, args=(job,), daemon=True).start()

    def keep(self, job):
        while True:
            try:
                job()
            except Exception as e:                    # one mistake must not end the watching
                print(job.__name__, type(e).__name__, e, file=sys.stderr, flush=True)
            time.sleep(5)

    def fast_loop(self):
        gpu, gpu_at = None, 0
        while True:
            if time.time() - self.viewed < 60 and time.time() - gpu_at > 6:
                gpu, gpu_at = graphics(), time.time()
            self.live = {"cpu": self.cpu.now(), "load": os.getloadavg()[0], "cores": os.cpu_count(), **memory(), "temps": temperatures(), "gpu": gpu}
            time.sleep(3)

    def slow_loop(self):
        while True:
            self.look()
            time.sleep(10)

    def look(self):
        conf = settings()
        docker, cs = containers()
        ok, failed = run("systemctl", "--failed", "--no-legend", "--plain", timeout=8)
        slow = {"docker": docker, "containers": cs, "drives": drives(conf), "backup": backup(conf),
                "failed": [x.split()[0] for x in failed.splitlines() if x.strip()] if ok else [],
                "restart": os.path.exists("/var/run/reboot-required"), "links": dict(conf["links"]),
                "uptime": float(read("/proc/uptime", "0").split()[0]), "at": time.time()}
        self.judge(slow, set(words(conf["dashboard"].get("ignore", ""))), conf)

    def judge(self, slow, ignore, conf):
        """What is wrong right now, and what has to be told."""
        bad, now = {}, time.time()
        if slow["docker"] not in ("running", "missing"):
            bad["docker"] = {"hangs": "Docker doesn't answer", "off": "Docker is off", "no permission": "The dashboard may not use Docker"}[slow["docker"]]
        for c in slow["containers"]:
            if c["state"] == "running":
                self.seen_running.add(c["name"])
            # stopped with an error, or stopped after we saw it run. One that did its job once and ended well is fine.
            elif c["level"] == "down" and c["name"] not in self.seen_running and re.match(r"(Exited \(0\)|Created)", c["status"]):
                c["level"] = "idle"
            if c["name"] in ignore:
                c["level"] = "idle" if c["level"] != "ok" else "ok"
            elif c["level"] == "down":
                bad["app " + c["name"]] = c["name"] + " is down"
            elif c["level"] == "warn" and "health: starting" not in c["status"]:
                bad["app " + c["name"]] = c["name"] + (" keeps restarting" if c["state"] == "restarting" else " is paused" if c["state"] == "paused" else " is unhealthy")
        if slow["docker"] == "running":
            self.seen_running &= {c["name"] for c in slow["containers"]}
        for d in slow["drives"]:
            if not d["mounted"]:
                bad["drive " + d["name"]] = f"The drive {d['name']} is missing"
            elif d["total"] and d["free"] < d["total"] * .05:
                bad["full " + d["name"]] = f"The drive {d['name']} is almost full"
        if slow["backup"] and slow["backup"]["state"] == "bad":
            bad["backup"] = slow["backup"]["text"].rstrip(".")
        for f in slow["failed"]:
            bad["service " + f] = f"The service {f} has failed"
        if slow["docker"] not in ("running", "missing"):            # we can't know how the apps are: keep what was told
            bad.update({k: v for k, v in self.told.items() if k.startswith("app ") and k not in bad})
        slow["problems"] = list(bad.values())
        self.first = {k: self.first.get(k, now) for k in bad}
        for k, text in bad.items():
            if k not in self.told and now - self.first[k] >= WAIT:
                self.told[k] = text
                self.tell("bad", text, conf)
        for k in [k for k in self.told if k not in bad]:
            self.tell("ok", "Fixed: " + self.told.pop(k), conf)
        with self.lock:
            self.slow = slow
        state = {"running": sorted(self.seen_running), "told": self.told}
        if state != self.memory:
            self.memory = json.loads(json.dumps(state))
            remember("watcher.json", state)

    def tell(self, kind, text, conf=None):
        self.events = (self.events + [{"t": time.time(), "kind": kind, "text": text}])[-300:]
        remember("events.json", self.events)
        token, chat = (conf["telegram"].get("token", ""), conf["telegram"].get("chat", "")) if conf else ("", "")
        if token and chat and kind in ("bad", "ok"):
            threading.Thread(target=self.send, args=(token, chat, ("⚠️ " if kind == "bad" else "✅ ") + text), daemon=True).start()

    @staticmethod
    def send(token, chat, text):
        body = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        for wait in (0, 30, 300):
            time.sleep(wait)
            try:
                urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=20).close()
                return
            except OSError as e:
                print("Telegram:", type(e).__name__, file=sys.stderr, flush=True)     # never the address: the key is in it

    def count_loop(self):
        while True:
            if time.time() - recall("storage.json", {}).get("at", 0) > 23.5 * 3600 and time.localtime().tm_hour in (5, 6, 7):
                self.count_now()
            time.sleep(300)

    def count_now(self):
        with self.lock:
            if self.counting and self.counting.poll() is None:
                return False
            self.counting = subprocess.Popen([sys.executable, str(HERE / "dashboard.py"), "--count"], stdin=subprocess.DEVNULL)
            return True

    # what the page asks for
    def overview(self):
        self.viewed = time.time()
        with self.lock:
            slow = dict(self.slow)
        day = time.time() - 86400
        return {**slow, "live": self.live, "ready": bool(slow and self.live), "now": time.time(), "name": settings()["dashboard"].get("name", "") or "Server",
                "events": [e for e in self.events if e["t"] > day][-50:], "version": VERSION}

    def storage(self):
        return storage(recall("storage.json", {}), self.slow.get("drives", []), bool(self.counting and self.counting.poll() is None))

    def names(self):
        return {c["name"] for c in self.slow.get("containers", [])}

    def logs(self, name):
        try:
            r = subprocess.run(["docker", "logs", "--tail", "120", name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=15)
            return r.stdout[-60000:] or "It hasn't written anything."
        except (OSError, subprocess.TimeoutExpired):
            return "Docker doesn't answer."

    def usage(self, name):
        ok, t = run("docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", name, timeout=12)
        a = t.strip().split("|")
        return {"cpu": a[0], "memory": a[1].split("/")[0].strip()} if ok and len(a) == 2 else {}

    def do(self, what, name=""):
        """Only these four things, and only with names that are really there."""
        if what == "restart" and name in self.names():
            ok, t = run("docker", "restart", name, timeout=90)
            said = f"{name} is restarted." if ok else f"{name} didn't restart: {t.strip()[:200]}"
        elif what in ("docker-start", "docker-restart", "reboot"):
            command = {"docker-start": ["systemctl", "start", "docker"], "docker-restart": ["systemctl", "restart", "docker"], "reboot": ["systemctl", "reboot"]}[what]
            ok, t = run("sudo", "-n", *command, timeout=120)
            said = {"docker-start": "Docker is started.", "docker-restart": "Docker is restarted.", "reboot": "The server restarts now. Give it a few minutes."}[what] if ok \
                else f"The dashboard isn't allowed to do that. Type it yourself: sudo {' '.join(command)}"
        else:
            return {"ok": False, "msg": "I don't know that one."}
        if ok:
            self.tell("done", said)
        return {"ok": ok, "msg": said}


# ── the password ─────────────────────────────────────────────────────────────────────────────────────────────────
def scramble(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26).hex()


class Door:
    """One password for looking, and once more for every button that changes something. Ten wrong ones: closed for 15 minutes."""
    def __init__(self):
        self.lock, self.wrong = threading.Lock(), collections.deque(maxlen=10)

    def right(self, password):
        p = recall("password.json", {})
        with self.lock:                                # one at a time, so many guesses at once don't get around the limit
            if len(self.wrong) == 10 and time.time() - self.wrong[0] < 900:
                return None
            if p and isinstance(password, str) and len(password) < 500 and hmac.compare_digest(scramble(password, bytes.fromhex(p["salt"])), p["hash"]):
                return True
            self.wrong.append(time.time())
            return False

    def ticket(self):
        t, all_ = secrets.token_urlsafe(32), recall("logins.json", {})
        all_ = {k: v for k, v in all_.items() if v > time.time()}
        all_[hashlib.sha256(t.encode()).hexdigest()] = time.time() + LOGIN_DAYS * 86400
        remember("logins.json", all_)
        return t

    def known(self, ticket):
        return bool(ticket) and recall("logins.json", {}).get(hashlib.sha256(ticket.encode()).hexdigest(), 0) > time.time()

    def forget(self, ticket):
        all_ = recall("logins.json", {})
        if all_.pop(hashlib.sha256((ticket or "").encode()).hexdigest(), None):
            remember("logins.json", all_)


def choose_password():
    a = getpass.getpass("New password (8 letters or more): ")
    if len(a) < 8:
        sys.exit("Too short. Nothing was changed.")
    if a != getpass.getpass("Once more: "):
        sys.exit("They aren't the same. Nothing was changed.")
    salt = secrets.token_bytes(16)
    remember("password.json", {"salt": salt.hex(), "hash": scramble(a, salt)})
    remember("logins.json", {})
    print("Saved. Every phone has to log in again.")


# ── the page ─────────────────────────────────────────────────────────────────────────────────────────────────────
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/icon.svg": ("icon.svg", "image/svg+xml"), "/app.webmanifest": ("app.webmanifest", "application/manifest+json")}


class Page(http.server.BaseHTTPRequestHandler):
    watcher = door = None
    demo = False
    timeout = 30
    server_version, sys_version = "dashboard", ""

    def log_message(self, *a):
        pass

    def answer(self, code, body, kind="application/json", cookie=None):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")):
            self.send_header(k, v)
        if cookie is not None:
            safe = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            self.send_header("Set-Cookie", f"dashboard={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age={LOGIN_DAYS * 86400 if cookie else 0}{safe}")
        self.end_headers()
        self.wfile.write(body)

    def ticket(self):
        m = re.search(r"(?:^|;\s*)dashboard=([\w-]+)", self.headers.get("Cookie", ""))
        return m[1] if m else ""

    def inside(self):
        return self.demo or self.door.known(self.ticket())

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            return self.answer(200, (HERE / "page" / name).read_bytes(), kind)
        if not url.path.startswith("/api/"):
            return self.answer(404, {"error": "not here"})
        if not self.inside():
            return self.answer(401, {"error": "log in", "password": bool(recall("password.json", {}))})
        name = urllib.parse.parse_qs(url.query).get("name", [""])[0]
        w = self.watcher
        if url.path == "/api/overview":
            return self.answer(200, w.overview())
        if url.path == "/api/storage":
            return self.answer(200, w.storage())
        if url.path == "/api/manual":
            return self.answer(200, {"text": read(HERE / "docs" / "manual.md")})
        if url.path == "/api/about":
            return self.answer(200, {"version": VERSION, "python": platform.python_version(), "linux": platform.freedesktop_os_release().get("PRETTY_NAME", "?"),
                                     "docker": w.slow.get("docker", "?"), "containers": len(w.names()), "demo": self.demo})
        if url.path in ("/api/logs", "/api/usage") and name in w.names():
            return self.answer(200, {"text": w.logs(name)} if url.path == "/api/logs" else w.usage(name))
        self.answer(404, {"error": "not here"})

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if self.headers.get("X-Dashboard") != "1" or not size.isdigit() or int(size) > 4000:     # another website can't send this
            self.close_connection = True
            return self.answer(400, {"ok": False, "msg": "No."})
        try:
            asked = json.loads(self.rfile.read(int(size)))
            assert isinstance(asked, dict)
        except (ValueError, AssertionError):
            return self.answer(400, {"ok": False, "msg": "No."})
        if self.path == "/api/login":
            right = self.demo or self.door.right(asked.get("password"))
            if right:
                return self.answer(200, {"ok": True}, cookie=self.door.ticket() if not self.demo else None)
            return self.answer(403, {"ok": False, "msg": "Wrong password." if right is False else "Too many wrong passwords. Try again in 15 minutes."})
        if not self.inside():
            return self.answer(401, {"ok": False, "msg": "Log in first."})
        if self.path == "/api/logout":
            self.door.forget(self.ticket())
            return self.answer(200, {"ok": True}, cookie="")
        if self.path == "/api/count":
            return self.answer(200, {"ok": True, "msg": "Counting now." if self.watcher.count_now() else "It's already counting."})
        if self.path == "/api/do":
            right = self.demo or self.door.right(asked.get("password"))
            if not right:
                return self.answer(403, {"ok": False, "password": True, "msg": "Wrong password." if right is False else "Too many wrong passwords. Try again in 15 minutes."})
            return self.answer(200, self.watcher.do(str(asked.get("what")), str(asked.get("name", ""))))
        self.answer(404, {"ok": False, "msg": "Not here."})


def main():
    a = argparse.ArgumentParser(description="A dashboard for your home server")
    a.add_argument("--password", action="store_true", help="choose the password")
    a.add_argument("--demo", action="store_true", help="a made-up server to look around in")
    a.add_argument("--count", action="store_true", help="count what takes the space, once")
    a = a.parse_args()
    if a.password:
        return choose_password()
    conf = settings()
    if a.count:
        return count(conf)
    if a.demo:
        from demo import Demo
        Page.demo, Page.watcher = True, Demo()
    else:
        Page.watcher, Page.door = Watcher(), Door()
        Page.watcher.start()
    where = ("127.0.0.1", int(os.environ.get("DASHBOARD_PORT", 8099))) if a.demo else (conf["dashboard"].get("listen", "") or "127.0.0.1", int(conf["dashboard"].get("port", "") or 8099))
    if not a.demo and not recall("password.json", {}):
        print("There is no password yet, so nobody can log in. Run: python3 dashboard.py --password", flush=True)
    http.server.ThreadingHTTPServer.daemon_threads = True
    server = http.server.ThreadingHTTPServer(where, Page)
    print(f"The dashboard is on http://{where[0]}:{where[1]}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
