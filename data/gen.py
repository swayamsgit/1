#!/usr/bin/env python3
"""Generate the synthetic 'Project Alpha' dataset (fictional data center build).

Everything here is invented. Vendors are fictional and marked synthetic. A fixed seed makes the
dataset reproducible. A handful of hand-placed 'traps' make the agent's job realistic: a late
submittal on the critical path, a vendor that never replies, a contradictory reply, a missing
document, a hidden exclusion in a bid, a deviation in a datasheet.
Run: python data/gen.py
"""
import csv, json, random
from datetime import date, timedelta
from pathlib import Path

import shutil
OUT = Path(__file__).resolve().parent / "project_alpha"
shutil.rmtree(OUT, ignore_errors=True)
(OUT / "docs").mkdir(parents=True, exist_ok=True)
(OUT / "specs").mkdir(parents=True, exist_ok=True)
random.seed(2027)
TODAY = date(2027, 1, 18)

def d(x): return x.isoformat()

VENDORS = [
 # id, name, email, behaviour, reply delay days
 ("V01","Northgate Electrical Co. (synthetic)","sales@northgate-electrical.example","responsive",1),
 ("V02","Halden Power Systems (synthetic)","projects@halden-power.example","slow",5),
 ("V03","Quillfeather Cooling (synthetic)","orders@quillfeather-cooling.example","responsive",2),
 ("V04","Brightwater Mechanical (synthetic)","pm@brightwater-mech.example","never",0),
 ("V05","Ostrander Generators (synthetic)","submittals@ostrander-gen.example","contradictory",2),
 ("V06","Marlow UPS & Battery (synthetic)","info@marlow-ups.example","responsive",3),
 ("V07","Kessel Fire Protection (synthetic)","bids@kessel-fire.example","responsive",2),
 ("V08","Tallis Cable Systems (synthetic)","accounts@tallis-cable.example","slow",6),
]
with open(OUT/"vendors.csv","w",newline="") as f:
    w = csv.writer(f); w.writerow(["vendor_id","name","email","synthetic"])
    for v in VENDORS: w.writerow([v[0],v[1],v[2],"yes"])
json.dump({v[0]:{"behaviour":v[3],"delay_days":v[4]} for v in VENDORS}, open(OUT/"vendor_behaviour.json","w"), indent=1)

# (package, spec section, vendor, item, fab lead weeks, install activity)
PACKAGES = [
 ("480V Switchgear","26 13 13","V01","480 V low-voltage switchgear lineup",30,"A210"),
 ("Medium-Voltage Transformers","26 12 00","V02","2500 kVA pad-mount transformers",48,"A200"),
 ("Chillers","23 64 16","V03","Air-cooled chillers, 600 ton",36,"A310"),
 ("CRAH Units","23 81 23","V04","Computer room air handlers",20,"A320"),
 ("Standby Generators","26 32 13","V05","2 MW diesel standby generators",52,"A230"),
 ("UPS Systems","26 33 53","V06","Static UPS 1200 kVA",28,"A240"),
 ("Fire Pump Package","21 30 00","V07","Electric fire pump and controller",16,"A410"),
 ("Cable and Tray","26 05 19","V08","LV power cable and cable tray",10,"A220"),
]
# schedule: need-by (install start) per activity
NEED = {"A200":"2027-12-20","A210":"2027-08-30","A220":"2027-06-01","A230":"2028-03-10","A240":"2027-08-25","A310":"2027-10-25","A320":"2027-07-20","A410":"2027-06-25"}
ACTS = [("A100","Site mobilisation","2026-11-02","2026-11-27",""),
        ("A110","Foundations and slab","2026-11-30","2027-02-26","A100"),
        ("A120","Structural steel","2027-01-11","2027-03-19","A110"),
        ("A130","Building envelope","2027-03-01","2027-06-25","A120"),
        ("A200","Install MV transformers","2027-12-20","2028-01-21","A130"),
        ("A210","Install 480V switchgear","2027-08-30","2027-10-01","A130"),
        ("A220","Pull LV cable and install tray","2027-06-01","2027-08-06","A130"),
        ("A230","Install standby generators","2028-03-10","2028-04-14","A130"),
        ("A240","Install UPS systems","2027-08-25","2027-09-24","A210"),
        ("A310","Install chillers","2027-10-25","2027-11-19","A130"),
        ("A320","Install CRAH units","2027-07-20","2027-08-20","A130"),
        ("A410","Install fire pump","2027-06-25","2027-07-16","A130"),
        ("A900","Integrated systems testing","2028-04-17","2028-06-30","A200,A230,A240,A310")]
with open(OUT/"schedule.csv","w",newline="") as f:
    w = csv.writer(f); w.writerow(["activity_id","name","start","finish","predecessors"])
    for a in ACTS: w.writerow(a)

# submittals: ~40, a mix of packages and component docs
STATUS_CHOICES = ["Approved","Approved as noted","Under review","Submitted","Revise and resubmit","Not submitted"]
rows = []
n = 0
for pkg, sec, vid, item, wk, act in PACKAGES:
    for kind in ["Product data","Shop drawings","Test reports","O&M manual","Samples/Certs"][: random.choice([4,5,5])]:
        n += 1
        sid = f"S-{n:03d}"
        req = date.fromisoformat(NEED[act]) - timedelta(weeks=wk) - timedelta(days=14)
        status = random.choices(STATUS_CHOICES, [3,2,2,2,1,2])[0]
        due = req + timedelta(days=random.randint(-5,20))
        sub = "" if status == "Not submitted" else d(due + timedelta(days=random.randint(-3,6)))
        rows.append([sid, pkg, sec, f"{item}: {kind}", vid, d(due), sub, status, "", ""])
# hand-placed traps (override)
def sid_of(pkg, kind):
    return next(r[0] for r in rows if r[1]==pkg and r[3].endswith(kind))

def setrow(pkg, kind, **kw):
    cols = ["id","package","spec","title","vendor","due","submitted","status","expected_resubmit","notes"]
    for r in rows:
        if r[1]==pkg and r[3].endswith(kind):
            for k,v in kw.items(): r[cols.index(k)] = v
            return
    raise SystemExit(f"trap target missing: {pkg} {kind}")
setrow("480V Switchgear","Product data", due="2026-12-04", submitted="", status="Not submitted", notes="Critical path: switchgear install 2027-08-30")
setrow("Medium-Voltage Transformers","Shop drawings", due="2026-12-14", submitted="", status="Not submitted", notes="")
setrow("CRAH Units","Product data", due="2026-12-20", submitted="", status="Not submitted", notes="")
setrow("CRAH Units","Shop drawings", due="2026-12-22", submitted="", status="Not submitted", notes="")
setrow("Standby Generators","Test reports", due="2026-12-18", submitted="", status="Not submitted", notes="")
setrow("Standby Generators","Product data", due="2026-12-10", submitted="2026-12-12", status="Under review", notes="")
setrow("UPS Systems","Product data", due="2026-12-12", submitted="2026-12-12", status="Under review", notes="")
setrow("480V Switchgear","Shop drawings", status="Under review", notes="Datasheet attached")
setrow("UPS Systems","Test reports", due="2026-12-28", submitted="", status="Not submitted", notes="")
setrow("Fire Pump Package","Product data", due="2027-01-04", submitted="", status="Not submitted", notes="")
setrow("Cable and Tray","Product data", due="2027-01-08", submitted="", status="Not submitted", notes="Low impact, lots of float")
with open(OUT/"submittals.csv","w",newline="") as f:
    w = csv.writer(f); w.writerow(["id","package","spec_section","title","vendor_id","due_date","submitted_date","status","expected_resubmit","notes"])
    w.writerows(rows)

# purchase orders
with open(OUT/"purchase_orders.csv","w",newline="") as f:
    w = csv.writer(f); w.writerow(["po_id","package","vendor_id","description","po_date","lead_time_weeks","promised_delivery","need_by","status","amount_usd_synthetic"])
    for i,(pkg,sec,vid,item,wk,act) in enumerate(PACKAGES,1):
        po_d = date(2026,12,1)+timedelta(days=random.randint(0,40))
        prom = po_d + timedelta(weeks=wk) + timedelta(days=random.randint(-7,7))
        w.writerow([f"PO-{1000+i}",pkg,vid,item,d(po_d),wk,d(prom),NEED[act],"Awaiting approved submittal",random.randint(180,2400)*1000])

# vendor email threads: some events pre-scheduled (arrive on a sim day irrespective of chasing)
INBOX = [
 {"id":"M-001","day":"2027-01-11","from":"pm@harbor-gc.example","subject":"Weekly submittal meeting notes","body":"Switchgear product data (S-001) still outstanding. Owner wants an update before the next OAC meeting. Please keep the log current."},
 {"id":"M-002","day":"2027-01-14","from":"projects@halden-power.example","subject":"Re: transformer submittal S-006","body":"We are waiting on factory test data. Expect to submit around 2027-02-05."},
 {"id":"M-003","day":"2027-01-16","from":"owner-rep@alpha-dc.example","subject":"Schedule reminder","body":"Integrated systems testing starts 2028-04-17 and is fixed by the commissioning agent."},
]
json.dump(INBOX, open(OUT/"inbox_seed.json","w"), indent=1)

# replies simulated per vendor behaviour; templates (the world, not the agent)
json.dump({
 "responsive":"Thanks for the nudge. Submittal {sid} will be uploaded by {date}. Regards, {vendor}.",
 "slow":"Apologies for the delay. Our engineering team will have {sid} ready by {date}.",
 "contradictory":"We already sent {sid} last month and it is approved. (Note: our records show it was never submitted. Please disregard if you cannot find it.)",
 "never":""
}, open(OUT/"reply_templates.json","w"), indent=1)

# specs
SPECS = {
"26 13 13":"""SECTION 26 13 13 - LOW-VOLTAGE SWITCHGEAR (synthetic excerpt)
1.01 Ratings: 480Y/277 V, 3-phase, 4-wire, 4000 A main bus, copper bus.
1.02 Short-circuit: minimum 65 kA RMS symmetrical interrupting rating at 480 V.
1.03 Enclosure: NEMA 1, front-accessible, with bolted bus connections.
1.04 Metering: power-quality meters with Modbus TCP on each main and feeder.
1.05 Seismic: IBC 2021 seismic certification for Importance Factor 1.5.
1.06 Documentation: submit product data, time-current curves, arc-flash study inputs, shop drawings.""",
"26 32 13":"""SECTION 26 32 13 - ENGINE GENERATORS (synthetic excerpt)
1.01 Rating: 2000 kW standby at 0.8 power factor, 480 V, 60 Hz.
1.02 Emissions: EPA Tier 2 minimum; Tier 4 Final required where the AHJ requires it.
1.03 Fuel: ultra-low-sulfur diesel, 48-hour run time at full load from base tank.
1.04 Sound: not greater than 75 dBA at 23 ft with weather-protective enclosure.
1.05 Controls: paralleling switchgear compatible, remote annunciator.""",
"26 33 53":"""SECTION 26 33 53 - STATIC UPS (synthetic excerpt)
1.01 Rating: 1200 kVA / 1080 kW, double-conversion online.
1.02 Efficiency: at least 96 % at 50 % to 100 % load in double-conversion mode.
1.03 Battery: lithium-ion, 10 minutes runtime at full load.
1.04 Input THD: not greater than 5 %.""",
}
for k,v in SPECS.items(): (OUT/"specs"/(k.replace(" ","_")+".txt")).write_text(v)

# supplier documents
(OUT/"docs"/f"{sid_of('480V Switchgear','Shop drawings')}_switchgear_datasheet.txt").write_text("""Northgate Electrical Co. (synthetic) - NG-4000 LV Switchgear datasheet rev B
Voltage: 480Y/277 V, 3-phase 4-wire. Main bus: 4000 A, copper.
Interrupting rating: 50 kA RMS symmetrical at 480 V.
Enclosure: NEMA 1, front-accessible, bolted bus connections.
Metering: power-quality meters with Modbus TCP on mains; feeders use analog meters.
Seismic: certified to IBC 2018 for Ip = 1.5.
""")
(OUT/"docs"/f"{sid_of('Standby Generators','Product data')}_generator_datasheet.txt").write_text("""Ostrander Generators (synthetic) - OG-2000 standby generator datasheet
Output: 2000 kW standby, 0.8 PF, 480 V, 60 Hz.
Emissions: EPA Tier 2 certified. Tier 4 Final available as option with SCR system at extra cost.
Fuel system: base tank sized for 36 hours at full load.
Sound level: 73 dBA at 23 ft with weather-protective enclosure.
Controls: paralleling-ready, remote annunciator included.
""")
(OUT/"docs"/f"{sid_of('UPS Systems','Product data')}_ups_datasheet.txt").write_text("""Marlow UPS & Battery (synthetic) - ML-1200 static UPS datasheet
Output: 1200 kVA / 1080 kW, double-conversion online.
Efficiency: 96.5 % at 50 % to 100 % load, double-conversion mode.
Battery: lithium-ion, 8 minutes at full load.
Input THD: 3 %.
""")

# bids for the switchgear package (bid leveling)
(OUT/"docs"/"BID_switchgear_northgate.txt").write_text("""BID: Northgate Electrical Co. (synthetic) - 480V Switchgear Package
Base price: USD 1,420,000. Delivery: 30 weeks ARO.
Includes: 4000 A lineup, 65 kA rating, factory testing, 1 day start-up supervision.
Exclusions: field start-up beyond 1 day, seismic anchorage hardware, freight to site.
Validity: 30 days. Payment: 30/60/10.
""")
(OUT/"docs"/"BID_switchgear_halden.txt").write_text("""BID: Halden Power Systems (synthetic) - 480V Switchgear Package
Base price: USD 1,310,000. Delivery: 36 weeks ARO.
Includes: 4000 A lineup, 65 kA rating, factory testing, start-up supervision (3 days), freight to site, seismic anchorage hardware.
Exclusions: power-quality meters (supplied by owner), commissioning support.
Validity: 60 days. Payment: 20/70/10.
""")
(OUT/"docs"/"BID_switchgear_quillfeather.txt").write_text("""BID: Quillfeather Cooling (synthetic) - 480V Switchgear Package (alternate scope)
Base price: USD 1,180,000. Delivery: 24 weeks ARO.
Includes: 4000 A lineup, 50 kA rating, factory testing.
Exclusions: start-up, freight, seismic hardware, metering, spare parts.
Validity: 14 days. Payment: 50/40/10.
""")
(OUT/"README.md").write_text("Synthetic Project Alpha dataset. Fictional vendors, invented numbers. Generated by data/gen.py (seed 2027). Not real client data.\n")
print("wrote", OUT)
