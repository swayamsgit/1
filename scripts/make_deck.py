from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
BG, GOLD, TXT, MUT, PAN = RGBColor(14,13,11), RGBColor(242,199,107), RGBColor(236,230,218), RGBColor(154,145,131), RGBColor(23,21,18)
P = Presentation(); P.slide_width = Inches(13.333); P.slide_height = Inches(7.5)
D = "/downloads/demo/"
def slide(title, kicker=None):
    s = P.slides.add_slide(P.slide_layouts[6]); s.background.fill.solid(); s.background.fill.fore_color.rgb = BG
    if kicker: tb(s, kicker.upper(), 0.7, 0.45, 8, 0.4, 12, GOLD, True)
    tb(s, title, 0.7, 0.8, 11.9, 1.0, 34, TXT, True); return s
def tb(s, text, x, y, w, h, size=18, color=TXT, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    t = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = t.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    lines = text if isinstance(text, list) else [text]
    for i, l in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = align; p.space_after = Pt(6)
        r = p.add_run(); r.text = l; r.font.size = Pt(size); r.font.color.rgb = color; r.font.bold = bold; r.font.name = "Calibri"
    return t
def box(s, x, y, w, h, title, body, tcolor=GOLD):
    r = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)); r.adjustments[0] = 0.06
    r.fill.solid(); r.fill.fore_color.rgb = PAN; r.line.color.rgb = RGBColor(42,38,32)
    tb(s, title, x + 0.2, y + 0.15, w - 0.4, 0.5, 16, tcolor, True); tb(s, body, x + 0.2, y + 0.65, w - 0.4, h - 0.7, 16, TXT)
def pic(s, f, x, y, w): s.shapes.add_picture(D + f, Inches(x), Inches(y), width=Inches(w))
def notes(s, t): s.notes_slide.notes_text_frame.text = t

s = slide("1", "Kaya AI Grand Challenge  |  Track 01  |  1.1 Amber Computer")
s.shapes[-1].text_frame.paragraphs[0].runs[0].font.size = Pt(80)
tb(s, "A contextually aware AGI for construction jobs. Hand it a job in plain English. It plans, uses real tools, asks before anything it cannot undo, and shows its work.", 0.7, 2.6, 9.5, 1.6, 26, TXT)
tb(s, "One entry, three challenges: it runs any job end to end (1.1) by breaking goals down and conducting specialist agents (1.2), over days, surviving restarts, never repeating itself (1.3).", 0.7, 4.2, 11.5, 1.0, 20, GOLD, True)
tb(s, ["Team: [team name]", "[Member 1, college]   [Member 2, college]   [Member 3, college]", "Division: Students"], 0.7, 5.3, 11, 1.4, 16, MUT)

s = slide("Project work is a chain of small steps", "The problem")
box(s, 0.7, 2.1, 3.9, 3.2, "Today", ["'Sort out the late submittals' means:", "open the log, find the late ones, check the schedule, email each vendor, wait, update the log, report.", "A person does every step."])
box(s, 4.7, 2.1, 3.9, 3.2, "Why chatbots fail here", ["They answer. They do not act, wait for days, or remember what they did.", "One duplicate email or invented date costs trust with a vendor or the owner."])
box(s, 8.7, 2.1, 3.9, 3.2, "What a PM needs", ["An agent that takes the job, asks before anything irreversible, keeps its own record, and can show where every number came from."])
tb(s, "1 is built for that: a contextually aware agent in the Amber Computer shape. Any job, end to end.", 0.7, 5.8, 11.5, 0.8, 20, GOLD, True)

s = slide("One job in, a finished job out", "What 1 does")
for i, (t, b) in enumerate([("1  Job", "Plain English, no template."), ("2  Plan", "The model plans its own steps and picks tools."), ("3  Act", "Reads the log, schedule, POs, inbox and documents. Calls specialists."), ("4  Ask", "Irreversible actions wait for a human yes."), ("5  Report", "Findings with sources and confidence. Unsure items go to a human.")]):
    box(s, 0.7 + i * 2.47, 2.3, 2.35, 2.6, t, b)
tb(s, "Demo job: 'Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk.'", 0.7, 5.5, 11.8, 1.0, 18, MUT)

s = slide("Architecture", "How it works")
box(s, 0.7, 2.0, 3.0, 1.2, "Agent loop", "Plan, act, observe. History saved in SQLite.")
box(s, 4.0, 2.0, 3.0, 1.2, "19 tools", "Log, POs, schedule, inbox, docs, drafts, updates.")
box(s, 7.3, 2.0, 2.7, 1.2, "Specialists", "Compliance, bid leveling, delivery risk.")
box(s, 10.2, 2.0, 2.4, 1.2, "MCP server", "Amber can call it.")
box(s, 0.7, 3.6, 3.0, 1.5, "Approval gate", "send_email is queued. A human approves, then it runs.")
box(s, 4.0, 3.6, 3.0, 1.5, "Idempotency", "Every irreversible action has a key. Retries never send twice.")
box(s, 7.3, 3.6, 2.7, 1.5, "Audit log", "Append-only JSONL of every step.")
box(s, 10.2, 3.6, 2.4, 1.5, "World", "Synthetic Project Alpha data, simulated vendor replies.")
tb(s, "Date math is done in code. The model never computes float, so risk numbers are reproducible.", 0.7, 5.6, 11.8, 0.8, 18, GOLD)

s = slide("Amber can rely on it without a human checking", "Trust rules, enforced in code")
for i, (t, b) in enumerate([("No invented sources", "finish() drops any finding that cites a ref the job never read."), ("No invented contacts", "Emails go only to known vendors or addresses seen in the inbox."), ("Evidence for edits", "A log update must cite a message or document read in this job."), ("Verbatim quotes", "Specialist quotes are checked against the source text. Prices must appear in the bid."), ("Confidence + handoff", "Below 0.6, or unverifiable, goes under needs_human. ask_human pauses the job."), ("Never twice", "Idempotency keys. A timeout after sending does not cause a second send.")]):
    box(s, 0.7 + (i % 3) * 4.1, 2.0 + (i // 3) * 2.5, 3.9, 2.25, t, b)

s = slide("Live: it drafts, then stops for approval", "Demo 1")
pic(s, "shot_approval.png", 0.7, 1.8, 7.6)
tb(s, ["Seven overdue submittals found, risk ranked, a chase email drafted for each vendor.", "Sending is irreversible, so each email waits for approval. Nothing has gone out.", "The approver sees the exact email text."], 8.6, 2.2, 4.1, 4.2, 18, TXT)

s = slide("Replies arrive, the log updates, sources cited", "Demo 1, after approval")
pic(s, "shot_report.png", 0.7, 1.8, 7.6)
tb(s, ["Five vendor replies updated the log, each edit citing the message it came from.", "Switchgear, transformers and UPS flagged at risk, with float in days from code.", "A vendor reply that contradicts our records is flagged, not believed.", "A vendor who never replies is escalated to a human."], 8.6, 2.2, 4.1, 4.2, 17, TXT)

s = slide("Specialists it calls, and that Amber can call directly", "Vertical agents")
pic(s, "shot_bids.png", 0.7, 1.8, 6.2)
box(s, 7.2, 1.8, 5.4, 1.5, "Spec compliance", "Complies, deviates or missing, with verbatim quotes from both documents. Caught 50 kA vs 65 kA, IBC 2018 vs 2021, 8 vs 10 min battery, 36 vs 48 h fuel.")
box(s, 7.2, 3.45, 5.4, 1.5, "Bid leveling", "Common scope matrix and hidden exclusions. No invented adder prices. Warns that prices are not like for like.")
box(s, 7.2, 5.1, 5.4, 1.4, "Delivery risk", "Ranks open submittals by schedule float. Deterministic.")

s = slide("Built to survive restarts and retries", "Reliability")
box(s, 0.7, 2.0, 3.9, 2.4, "Crash recovery", "In the demo recording the process was killed mid job. It resumed from SQLite: 7 emails sent, 5 log edits, no duplicates.")
box(s, 4.7, 2.0, 3.9, 2.4, "Fault injection", "ONE_CHAOS=1 makes a send time out after the server accepted it. The retry returns 'already sent'.")
box(s, 8.7, 2.0, 3.9, 2.4, "Tests", "7 offline tests: risk math, unknown recipient refused, idempotent send, evidence rule, invented sources dropped, wait blocked while approvals pending, restart.")
tb(s, "Tools failing never kill a job. The error goes back to the model, which retries, picks another route or asks a human.", 0.7, 4.9, 11.8, 1.0, 20, GOLD)

s = slide("Models, cost, speed, data", "Honest numbers")
box(s, 0.7, 2.0, 3.9, 3.0, "Models and cost", "Gemini API free tier. gemini-3.5-flash-lite for the agent and specialists, gemini-3.5-flash as fallback. $0 per run. A job is roughly 6 to 15 model calls.")
box(s, 4.7, 2.0, 3.9, 3.0, "Speed", "Chase-late-submittals job reaches its approval step in about 7 to 10 s. Full cycle with approval, 7 simulated days and the report took about 25 s. One specialist call, 4 to 5 s.")
box(s, 8.7, 2.0, 3.9, 3.0, "Data", "All synthetic, seeded generator in the repo: 36 submittals, 8 POs, 13 activities, 8 fictional vendors, 3 specs, 3 datasheets, 3 bids. No real client data.")
tb(s, "Limits: the mailbox and vendor replies are simulated, specialists read text not PDFs, risk uses a 14 day review plus PO lead time.", 0.7, 5.5, 11.8, 1.0, 16, MUT)

P.save("/downloads/demo/1_pitch_deck.pptx"); print("saved", len(P.slides))
