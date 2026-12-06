import subprocess, os
from PIL import Image, ImageDraw, ImageFont
D = "/downloads/demo"; F = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
if not os.path.exists(F):
    import glob; F = glob.glob("/usr/share/fonts/**/*Bold.ttf", recursive=True)[0]
def card(name, title, sub):
    im = Image.new("RGB", (1280, 720), (14, 13, 11)); d = ImageDraw.Draw(im)
    d.text((640, 300), title, font=ImageFont.truetype(F, 96), fill=(242, 199, 107), anchor="mm")
    for i, line in enumerate(sub): d.text((640, 400 + i * 40), line, font=ImageFont.truetype(F, 28), fill=(236, 230, 218), anchor="mm")
    d.line((480, 350, 800, 350), fill=(217, 164, 65), width=3); im.save(f"{D}/{name}.png")
card("intro", "1", ["A construction job agent", "Kaya AI Grand Challenge  |  Track 01  |  Amber Computer"])
card("outro", "1", ["Gated actions. Full audit log. Sources and confidence on every answer.", "MCP server  |  Free tier  |  $0 per run"])
def dur(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]).decode())
parts = []
for name, kind in [("intro", "img"), ("A", "vid"), ("B", "vid"), ("D", "vid"), ("C", "vid"), ("outro", "img")]:
    a = f"{D}/audio/{name}.wav"; ad = dur(a); out = f"{D}/p_{name}.mp4"
    if kind == "img":
        cmd = ["ffmpeg", "-y", "-loop", "1", "-i", f"{D}/{name}.png", "-i", a, "-t", str(ad + 1.2)]
        vf = "scale=1280:720,format=yuv420p"
    else:
        v = f"{D}/seg{name}.webm"; vd = dur(v); total = max(vd, ad + 1.2)
        cmd = ["ffmpeg", "-y", "-i", v, "-i", a, "-t", str(total)]
        vf = f"scale=1280:720,fps=25,tpad=stop_mode=clone:stop_duration={max(0, total - vd):.2f},format=yuv420p"
    cmd += ["-vf", vf, "-af", "apad", "-shortest", "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-r", "25", "-c:a", "aac", "-ar", "44100", "-ac", "2", out]
    if kind == "img": cmd.remove("-shortest")
    subprocess.run(cmd, check=True, capture_output=True); parts.append(out)
open(f"{D}/list.txt", "w").write("\n".join(f"file '{p}'" for p in parts))
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", f"{D}/list.txt", "-c", "copy", f"{D}/one_demo.mp4"], check=True, capture_output=True)
print("duration", dur(f"{D}/one_demo.mp4"))
