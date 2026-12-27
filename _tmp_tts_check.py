import base64, json, os, shutil, subprocess, sys, tempfile, time, urllib.request
import websocket

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9333
shots_dir = sys.argv[1]
os.makedirs(shots_dir, exist_ok=True)
profile = tempfile.mkdtemp(prefix="ttscheck_")
proc = subprocess.Popen([
    CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
    f"--user-data-dir={profile}", "--no-first-run", "--disable-gpu",
    "--window-size=1280,900", "about:blank"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def get_ws():
    for _ in range(50):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json") as r:
                tabs = json.load(r)
            page = [t for t in tabs if t.get("type") == "page"][0]
            return websocket.create_connection(page["webSocketDebuggerUrl"], timeout=20)
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("Chrome CDP not ready")

ws = get_ws()
seq = 0
def cmd(method, params=None):
    global seq
    seq += 1
    ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == seq:
            if "error" in msg:
                raise RuntimeError(f"{method}: {msg['error']}")
            return msg.get("result", {})

def ev(expr, awaitPromise=False):
    res = cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": awaitPromise})
    if "exceptionDetails" in res:
        raise RuntimeError(res["exceptionDetails"])
    return res["result"].get("value")

def navigate(url):
    cmd("Page.navigate", {"url": url})
    for _ in range(100):
        try:
            if ev("document.readyState") == "complete":
                break
        except Exception:
            pass
        time.sleep(0.1)
    time.sleep(0.4)

cmd("Page.enable")
cmd("Runtime.enable")
stub = r"""
(() => {
  window.__spoken = [];
  class FakeUtterance {
    constructor(text) { this.text = text; this.lang = ''; this.voice = null; this.onend = null; this.onerror = null; }
  }
  window.SpeechSynthesisUtterance = FakeUtterance;
  const fakeSynth = {
    speaking: false,
    pending: false,
    getVoices() {
      return [
        { name: 'English Singapore', lang: 'en-SG' },
        { name: 'Mandarin CN', lang: 'zh-CN' }
      ];
    },
    cancel() { this.speaking = false; this.pending = false; },
    speak(u) {
      window.__spoken.push({ text: u.text, lang: u.lang, voice: u.voice && u.voice.name });
      this.speaking = true;
      setTimeout(() => {
        this.speaking = false;
        if (typeof u.onend === 'function') u.onend();
      }, 60);
    }
  };
  Object.defineProperty(window, 'speechSynthesis', { value: fakeSynth, configurable: true });
})();
"""
cmd("Page.addScriptToEvaluateOnNewDocument", {"source": stub})

navigate("http://127.0.0.1:5000/admin/login")
ev("""
(async () => {
  const r1 = await fetch('/admin/login', { method: 'POST', headers: {'Content-Type':'application/x-www-form-urlencoded'}, body: 'organisation_id=1' });
  const r2 = await fetch('/mode', { method: 'POST', headers: {'Content-Type':'application/x-www-form-urlencoded'}, body: 'mode=user' });
  return [r1.status, r2.status];
})()
""", awaitPromise=True)

INSPECT = r"""
(() => {
  const btns = Array.from(document.querySelectorAll('[data-tts-target]'));
  return {
    viewport: { w: innerWidth, h: innerHeight },
    overflow: { doc: document.documentElement.scrollWidth - document.documentElement.clientWidth, body: document.body.scrollWidth - document.body.clientWidth },
    buttons: btns.map((b) => {
      const r = b.getBoundingClientRect();
      const cs = getComputedStyle(b);
      const target = document.getElementById(b.getAttribute('data-tts-target'));
      const txt = target ? (target.textContent || '').replace(/\s+/g, ' ').trim() : null;
      return {
        target: b.getAttribute('data-tts-target'),
        zh: b.getAttribute('data-tts-lang') === 'zh-CN',
        hidden: b.hidden,
        text: b.textContent.trim(),
        w: Math.round(r.width * 10) / 10,
        h: Math.round(r.height * 10) / 10,
        x: Math.round(r.left),
        y: Math.round(r.top),
        radius: cs.borderRadius,
        pad: cs.paddingLeft + '/' + cs.paddingRight,
        fontSize: cs.fontSize,
        fits: b.scrollWidth <= b.clientWidth + 1,
        inViewport: r.left >= -1 && r.right <= innerWidth + 1,
        targetText: txt
      };
    })
  };
})()
"""

def report(label):
    data = ev(INSPECT)
    print("\n===", label, "===")
    print("viewport", data["viewport"], "overflow", data["overflow"])
    for b in data["buttons"]:
        print(f"{b['target']:<28} zh={str(b['zh']):<5} hidden={str(b['hidden']):<5} text={b['text']!r:<8} {b['w']}x{b['h']} @({b['x']},{b['y']}) radius={b['radius']} pad={b['pad']} font={b['fontSize']} fits={b['fits']} inVP={b['inViewport']}")
        if b['hidden'] or not b['inViewport'] or not b['fits']:
            print("   PROBLEM:", b['target'], "targetText=", repr(b['targetText'])[:80])
    for b in data["buttons"]:
        if not b["zh"] and b["targetText"] and "中文" in b["targetText"]:
            print("LEAK English target contains 中文:", b["target"], repr(b["targetText"]))
    return data

def save_png(name, beyond=False):
    params = {"format": "png"}
    if beyond:
        params["captureBeyondViewport"] = True
    png = cmd("Page.captureScreenshot", params)["data"]
    with open(os.path.join(shots_dir, name), "wb") as f:
        f.write(base64.b64decode(png))

navigate("http://127.0.0.1:5000/user")
report("desktop /user")
res = ev("""
(() => {
  const btns = Array.from(document.querySelectorAll('[data-tts-target]'));
  const out = [];
  for (const b of btns) {
    b.click();
    const last = window.__spoken[window.__spoken.length - 1];
    out.push({ target: b.getAttribute('data-tts-target'), zh: b.getAttribute('data-tts-lang') === 'zh-CN', spoken: last, pressed: b.getAttribute('aria-pressed') });
    b.click();
  }
  return out;
})()
""")
print("\n=== click tests /user ===")
for row in res:
    print(row)

cmd("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
time.sleep(0.3)
save_png("desktop_user.png")

cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
time.sleep(0.5)
report("mobile 390 /user")
save_png("mobile_user_390.png", beyond=True)

cmd("Emulation.setDeviceMetricsOverride", {"width": 360, "height": 800, "deviceScaleFactor": 1, "mobile": True})
time.sleep(0.4)
report("mobile 360 /user")

cmd("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
navigate("http://127.0.0.1:5000/user/report")
report("desktop /user/report")
res2 = ev("""
(() => {
  const btns = Array.from(document.querySelectorAll('[data-tts-target]'));
  return btns.map((b) => {
    b.click();
    const last = window.__spoken[window.__spoken.length - 1];
    const out = { target: b.getAttribute('data-tts-target'), zh: b.getAttribute('data-tts-lang') === 'zh-CN', spoken: last, pressed: b.getAttribute('aria-pressed') };
    b.click();
    return out;
  });
})()
""")
print("\n=== click tests /user/report ===")
for row in res2:
    print(row)
save_png("desktop_report.png")

cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
time.sleep(0.4)
report("mobile 390 /user/report")
save_png("mobile_report_390.png")

ws.close()
proc.terminate()
try:
    proc.wait(timeout=5)
except Exception:
    pass
subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.3)
shutil.rmtree(profile, ignore_errors=True)
