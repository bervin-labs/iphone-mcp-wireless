#!/usr/bin/env python3
"""Fast wireless iPhone control through WebDriverAgent (no cable, no Mac window).

Start the agent once over the CoreDevice Wi-Fi link, keep one session open,
and talk to it over one keep-alive HTTP connection with speed settings on.

Usage:
  iphone.py start            start the agent (reuses the prebuilt xctestrun)
  iphone.py stop             stop the agent
  iphone.py status           agent status, lock state, active app
  iphone.py launch <bundle>  open an app by bundle id
  iphone.py tap X Y          tap a point (points, not pixels)
  iphone.py tapid <id>       tap the element with this accessibility id
  iphone.py type <text>      type into the focused field, one call
  iphone.py shot [file]      scaled JPEG screenshot (default: print size only)
  iphone.py source           accessibility tree (depth-limited)
  iphone.py bench            time the basic operations (harmless: Settings app)
Env: IPHONE_UDID (default: first reachable paired iPhone), WDA_DIR (default ./wda), IPHONE_URL (skip discovery), IPHONE_SLOW=1 (no speed settings).
"""
import base64
import http.client
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WDA_DIR = Path(os.environ.get("WDA_DIR", HERE / "wda"))
STATE = Path(os.environ.get("IPHONE_STATE", HERE / ".state.json"))


def find_udid():
    """IPHONE_UDID, else the first paired physical iPhone that devicectl can reach."""
    if os.environ.get("IPHONE_UDID"):
        return os.environ["IPHONE_UDID"]
    out = subprocess.run(["xcrun", "devicectl", "list", "devices"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        m = re.search(r"\b([0-9A-F]{8}-[0-9A-F]{16})\b", line)
        if m and ("available" in line or "connected" in line) and "iPhone" in line:
            return m.group(1)
    sys.exit("no reachable paired iPhone: pair it once and join the same Wi-Fi, or set IPHONE_UDID")
LOG = WDA_DIR / "wda-agent.log"
PORT = 8100

FAST_SETTINGS = {
    "waitForIdleTimeout": 0,          # do not wait for the app to go idle
    "animationCoolOffTimeout": 0,     # do not wait for animations to end
    "snapshotMaxDepth": 25,           # shallower accessibility tree
    "maxTypingFrequency": 120,        # keys per minute ceiling (default 60)
    "screenshotQuality": 2,           # 0 = PNG max, 2 = low-quality JPEG
    "mjpegScalingFactor": 50,
    "useFirstMatch": True,            # stop at the first matching element
    "shouldUseCompactResponses": True,
    "keyboardAutocorrection": False,  # no autocorrect rewriting typed terms
    "keyboardPrediction": False,
    "reduceMotion": True,             # shorter system animations
}


def load_state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def save_state(s):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s))


def discover_url():
    if os.environ.get("IPHONE_URL"):
        return os.environ["IPHONE_URL"].rstrip("/")
    for log in (LOG, WDA_DIR / "wda-run2.log", WDA_DIR / "wda-run.log"):
        if log.exists():
            hits = re.findall(r"ServerURLHere->(http://[^<]+)<-ServerURLHere", log.read_text(errors="ignore"))
            if hits:
                return hits[-1].rstrip("/")
    st = load_state()
    if st.get("url"):
        return st["url"]
    sys.exit("no agent address: run `iphone.py start` first")


class WDA:
    def __init__(self, url=None):
        self.url = url or discover_url()
        m = re.match(r"http://(?:\[([^\]]+)\]|([^:/]+)):(\d+)", self.url)
        self.host, self.port = m.group(1) or m.group(2), int(m.group(3))
        self.conn = None
        self.sid = None

    def _req(self, method, path, body=None, timeout=60):
        data = json.dumps(body).encode() if body is not None else None
        for attempt in (1, 2):
            if self.conn is None:
                self.conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
            try:
                self.conn.request(method, path, body=data,
                                  headers={"Content-Type": "application/json", "Connection": "keep-alive"})
                r = self.conn.getresponse()
                raw = r.read()
                out = json.loads(raw) if raw else {}
                if r.status >= 400:
                    raise RuntimeError(f"{method} {path} -> {r.status}: {json.dumps(out.get('value', out))[:300]}")
                return out
            except (http.client.HTTPException, ConnectionError, OSError):
                self.conn = None
                if attempt == 2:
                    raise

    def status(self):
        return self._req("GET", "/status", timeout=5)["value"]

    def session(self):
        """Reuse the saved session if the agent still knows it, else open one."""
        if self.sid:
            return self.sid
        st = load_state()
        if st.get("sid") and st.get("url") == self.url:
            try:
                self._req("GET", f"/session/{st['sid']}")
                self.sid = st["sid"]
                return self.sid
            except Exception:
                pass
        v = self._req("POST", "/session", {"capabilities": {"alwaysMatch": {}}})
        self.sid = v.get("sessionId") or v["value"]["sessionId"]
        if not os.environ.get("IPHONE_SLOW"):
            self._req("POST", f"/session/{self.sid}/appium/settings", {"settings": FAST_SETTINGS})
        st = load_state()
        st.update({"url": self.url, "sid": self.sid})  # keep the agent pid for `stop`
        save_state(st)
        return self.sid

    def s(self, method, path, body=None):
        return self._req(method, f"/session/{self.session()}{path}", body)

    def locked(self):
        return self._req("GET", "/wda/locked")["value"]

    def active_app(self):
        return self._req("GET", "/wda/activeAppInfo")["value"]

    def launch(self, bundle):
        return self.s("POST", "/wda/apps/activate", {"bundleId": bundle})

    def tap(self, x, y):
        """One W3C action tap: measured 530 ms against 813 ms for /wda/tap."""
        return self.taps([(x, y)], pause_ms=0)

    def taps(self, points, pause_ms=20):
        """Several taps in one W3C actions call (one round trip)."""
        acts = []
        for x, y in points:
            acts += [{"type": "pointerMove", "duration": 0, "x": x, "y": y},
                     {"type": "pointerDown", "button": 0},
                     {"type": "pause", "duration": 10},
                     {"type": "pointerUp", "button": 0}]
            if pause_ms:
                acts.append({"type": "pause", "duration": pause_ms})
        return self.s("POST", "/actions", {"actions": [
            {"type": "pointer", "id": "finger1", "parameters": {"pointerType": "touch"}, "actions": acts}]})

    def find(self, using, value):
        v = self.s("POST", "/element", {"using": using, "value": value})["value"]
        return v.get("ELEMENT") or next(iter(v.values()))

    def tap_id(self, acc_id):
        el = self.find("accessibility id", acc_id)
        return self.s("POST", f"/element/{el}/click")

    def type(self, text):
        return self.s("POST", "/wda/keys", {"value": list(text)})

    def screenshot(self):
        return base64.b64decode(self._req("GET", "/screenshot")["value"])

    def source(self):
        return self.s("GET", "/source?format=description")["value"]


def start_agent():
    xctestrun = next((WDA_DIR / "dd/Build/Products").glob("*.xctestrun"), None)
    if not xctestrun:
        sys.exit(f"no prebuilt xctestrun under {WDA_DIR}/dd/Build/Products")
    t0 = time.time()
    LOG.write_text("")
    log = open(LOG, "a")
    p = subprocess.Popen(["xcodebuild", "test-without-building", "-xctestrun", str(xctestrun),
                          "-destination", f"id={find_udid()}", "-test-timeouts-enabled", "NO"],
                         stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    while time.time() - t0 < 180:
        txt = LOG.read_text(errors="ignore")
        m = re.findall(r"ServerURLHere->(http://[^<]+)<-ServerURLHere", txt)
        if m:
            url = m[-1].rstrip("/")
            save_state({"url": url, "pid": p.pid})
            print(json.dumps({"url": url, "start_s": round(time.time() - t0, 1), "pid": p.pid}))
            return url
        if "Unlock" in txt and "to Continue" in txt:
            print("waiting: unlock the iPhone", file=sys.stderr)
        if p.poll() is not None:
            sys.exit("agent exited; see " + str(LOG))
        time.sleep(0.5)
    sys.exit("agent did not start in 180 s; see " + str(LOG))


def stop_agent():
    st = load_state()
    pids = [st["pid"]] if st.get("pid") else []
    if not pids:  # fall back to any xcodebuild running this agent's xctestrun
        out = subprocess.run(["pgrep", "-f", "WebDriverAgentRunner.*xctestrun"], capture_output=True, text=True).stdout
        pids = [int(p) for p in out.split()]
    for pid in pids:
        for kill in (lambda p: os.killpg(p, 15), lambda p: os.kill(p, 15)):
            try:
                kill(pid)
                break
            except (ProcessLookupError, PermissionError):
                continue
    save_state({})
    print("stopped")


def timed(fn, n=1):
    best = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        best.append(time.perf_counter() - t)
    best.sort()
    return round(best[len(best) // 2] * 1000)


def bench(w):
    """Harmless timings in the Settings app (no taps outside it, no saved screenshots)."""
    w.launch("com.apple.Preferences")
    time.sleep(1)
    r = {}
    r["status_ms"] = timed(w.status, 5)
    r["screenshot_ms"] = timed(w.screenshot, 3)
    r["screenshot_kb"] = round(len(w.screenshot()) / 1024)
    r["source_ms"] = timed(w.source, 3)
    r["activate_app_ms"] = timed(lambda: w.launch("com.apple.Preferences"), 3)
    sz = w.s("GET", "/window/size")["value"]
    # tap the status-bar strip at the top centre: no control there
    r["tap_ms"] = timed(lambda: w.tap(sz["width"] // 2, 8), 3)
    r["taps3_batched_ms"] = timed(lambda: w.taps([(sz["width"] // 2, 8)] * 3), 3)
    w.s("POST", "/wda/apps/terminate", {"bundleId": "com.apple.Preferences"})
    return r


def main():
    a = sys.argv[1:] or ["status"]
    cmd = a[0]
    if cmd == "start":
        return start_agent()
    if cmd == "stop":
        return stop_agent()
    w = WDA()
    if cmd == "status":
        print(json.dumps({"ready": w.status().get("ready"), "locked": w.locked(), "active": w.active_app()}))
    elif cmd == "launch":
        w.launch(a[1]); print("ok")
    elif cmd == "tap":
        w.tap(float(a[1]), float(a[2])); print("ok")
    elif cmd == "tapid":
        w.tap_id(a[1]); print("ok")
    elif cmd == "type":
        w.type(" ".join(a[1:])); print("ok")
    elif cmd == "shot":
        img = w.screenshot()
        if len(a) > 1:
            Path(a[1]).write_bytes(img)
        print(f"{len(img)//1024} KB")
    elif cmd == "source":
        print(w.source())
    elif cmd == "bench":
        print(json.dumps(bench(w), indent=1))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
