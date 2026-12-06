"""Record the demo segments of the web console with Playwright (system Chrome).
usage: python scripts/record_demo.py A|B|D|C|E   (state persists in ONE_DB between segments)"""
import os, sys, time, threading, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import uvicorn
from playwright.sync_api import sync_playwright
from one import store

seg = sys.argv[1]; OUT = "/downloads/demo"; os.makedirs(OUT, exist_ok=True)
if seg == "A": store.reset(True)
cfg = uvicorn.Config("one.web:app", port=8021, log_level="warning"); srv = uvicorn.Server(cfg)
threading.Thread(target=srv.run, daemon=True).start(); time.sleep(2)

def wait_text(pg, needle, timeout=90, absent=None):
    t0 = time.time()
    while time.time() - t0 < timeout:
        t = pg.inner_text("#main")
        if (needle == "DONE" and pg.query_selector("#main .st.done")) or (needle != "DONE" and needle in t) and (absent is None or absent not in t): return True
        time.sleep(1)
    return False

def pause(pg, s): pg.wait_for_timeout(int(s * 1000))

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 1440, "height": 810}, record_video_dir=f"/tmp/vid{seg}", record_video_size={"width": 1440, "height": 810})
    pg = ctx.new_page(); pg.goto("http://localhost:8021"); pause(pg, 2.5); pg.mouse.move(720, 405)
    if seg == "A":
        pg.click("text=Chase late submittals"); pause(pg, 2.5)
        pg.click("text=Run job")
        wait_text(pg, "Waiting for your approval", 90); pause(pg, 4)
        pg.screenshot(path=f"{OUT}/shot_approval.png")
        pg.mouse.wheel(0, 380); pause(pg, 4); pg.mouse.wheel(0, -380); pause(pg, 2)
    if seg == "B":
        pg.click(".job"); pause(pg, 3)
        pg.click("text=Approve >> nth=0"); pause(pg, 3)
        pg.screenshot(path=f"{OUT}/shot_oneapproved.png")
        pg.click("text=Approve all"); pause(pg, 8)
        pg.screenshot(path=f"{OUT}/shot_running.png")
    if seg == "D":
        pg.click(".job"); pause(pg, 4)
        pg.screenshot(path=f"{OUT}/shot_report.png")
        for _ in range(4): pg.mouse.wheel(0, 260); pause(pg, 2.2)
        pg.screenshot(path=f"{OUT}/shot_report2.png")
        for _ in range(4): pg.mouse.wheel(0, -260); pause(pg, 0.6)
        pause(pg, 2)
    if seg == "C":
        pg.click("text=Bids + compliance"); pause(pg, 2); pg.click("text=Run job")
        wait_text(pg, "DONE", 100); pause(pg, 3)
        pg.screenshot(path=f"{OUT}/shot_bids.png")
        for _ in range(3): pg.mouse.wheel(0, 300); pause(pg, 2.5)
        pg.screenshot(path=f"{OUT}/shot_bids2.png"); pause(pg, 2)
    if seg == "E":   # the /console page: history, queue, report, audit, upload, schedules
        pg.goto("http://localhost:8021/console"); pause(pg, 3)
        pg.screenshot(path=f"{OUT}/shot_console.png")
        pg.mouse.wheel(0, 420); pause(pg, 3)
        pg.fill("#aq", "send_email"); pg.click("text=Search"); pause(pg, 3)
        pg.mouse.wheel(0, 500); pause(pg, 3)
        pg.fill("#sgoal", "Chase every submittal more than a week late and tell me what puts the schedule at risk."); pg.click("text=Add schedule"); pause(pg, 2.5)
        pg.screenshot(path=f"{OUT}/shot_console2.png"); pause(pg, 2)
    ctx.close(); b.close()
vids = [f for f in os.listdir(f"/tmp/vid{seg}") if f.endswith(".webm")]
shutil.copy(f"/tmp/vid{seg}/{vids[0]}", f"{OUT}/seg{seg}.webm"); print("saved", seg)
