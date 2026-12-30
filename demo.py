"""A made-up server, for looking around before you install anything, and for the pictures on the front page. Nothing here is real."""
import math, time

G, T, GI = 1e9, 1e12, 2**30


class Demo:
    def __init__(self):
        self.start, self.down, self.events, self.counted = time.time(), {"photos_server"}, [], time.time() - 3 * 3600
        self.add(-6.2 * 3600, "bad", "recipes is down")
        self.add(-6.1 * 3600, "ok", "Fixed: recipes is down")
        self.add(-360, "bad", "photos_server is down")

    def add(self, when, kind, text):
        self.events.append({"t": time.time() + when, "kind": kind, "text": text})

    def names(self):
        return {c["name"] for c in self.containers()}

    def containers(self):
        out = []
        for name, image, group, days in (("films", "jellyfin/jellyfin", "", 12), ("lights", "home-assistant/home-assistant", "", 12), ("music", "deluan/navidrome", "", 5), ("recipes", "mealie-recipes/mealie", "", 1),
                                         ("photos_server", "immich-app/immich-server", "photos", 12), ("photos_database", "immich-app/postgres", "photos", 12), ("photos_faces", "immich-app/immich-machine-learning", "photos", 12)):
            off = name in self.down
            out.append({"name": name, "image": image, "group": group, "state": "exited" if off else "running", "status": "Exited (1) 6 minutes ago" if off else f"Up {days} day{'s' if days > 1 else ''}" + (" (healthy)" if "photos" in name else ""), "level": "down" if off else "ok"})
        return out

    def drives(self):
        return [{"name": n, "path": p, "mounted": True, "total": t, "used": u, "free": t - u} for n, p, t, u in
                (("System", "/", 240 * G, 71 * G), ("Drive A", "/media/a", 8 * T, 4.9 * T), ("Drive B", "/media/b", 4 * T, 2.1 * T))]

    def overview(self):
        w = math.sin(time.time() / 9)
        return {"ready": True, "now": time.time(), "name": "Our server", "version": "demo", "docker": "running", "containers": self.containers(), "drives": self.drives(), "links": {"films": "https://example.com"},
                "live": {"cpu": 14 + 6 * w, "load": .9 + .2 * w, "cores": 12, "ram_total": 15.5 * GI, "ram_used": (7.1 + .1 * w) * GI, "swap_total": 4 * GI, "swap_used": .4 * GI, "temps": {"Processor": 47 + w, "SSD": 39, "Drive 1": 34, "Drive 2": 33}, "gpu": {"busy": 6, "used": 1.8 * GI, "total": 8 * GI, "temp": 44}},
                "backup": {"at": time.time() - 5.4 * 3600, "size": 1.9 * G, "count": 14, "state": "ok", "text": ""}, "failed": [], "restart": False, "uptime": 12.3 * 86400,
                "problems": [n + " is down" for n in sorted(self.down)], "events": self.events}

    def storage(self):
        groups = [("Photos", 2.1 * T, 6.2 * G), ("Films", 1.3 * T, 18 * G), ("Videos", 1.05 * T, 22 * G), ("Shows", .98 * T, 14 * G), ("Backups", .62 * T, 0), ("Games", .24 * T, 0), ("Podcasts", 61 * G, 1.4 * G), ("Music", 48 * G, .3 * G)]
        left = {"System": -1, "Drive A": 370, "Drive B": 2190}
        return {"running": False, "at": self.counted, "closed": 0, "groups": [{"name": n, "bytes": b, "week": w} for n, b, w in groups], "drives": [dict(d, left=left[d["name"]]) for d in self.drives()]}

    slow = {"docker": "running"}

    def logs(self, name):
        return ("Starting the photo server\nConnecting to the database\nError: the database isn't ready yet\nStopped\n" if name in self.down else "Started\nReady, waiting for visitors\n") + "\n(made up, this is the demo)"

    def usage(self, name):
        return {"cpu": "1.24%", "memory": "412MiB"}

    def count_now(self):
        self.counted = time.time()
        return True

    def do(self, what, name=""):
        if what == "restart":
            self.down.discard(name)
            self.add(0, "ok", f"Fixed: {name} is down")
        return {"ok": True, "msg": f"{name or 'It'} is restarted. (Only pretend, this is the demo.)"}
