# Dental equipment dashboard.  Run: python server.py   Open: http://localhost:8000
import json, time, csv
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

KEY = "change-this-key"   # same as ESP32
PIN = "1234"              # valve PIN: change it
PORT = 8000
MAX_OPEN = 10             # seconds the valve may stay open per press
BRANCHES = {"Unaizah":16, "Buraidah":14, "Bukayriyah":10, "Al Rass":11, "Riyadh":10, "Al Khobar":10, "Hail":10}
# Normal ranges are EXAMPLES: set them from your healthy machines
LIMITS = {"chair_air":(4.5,7), "chair_water":(1.5,3.5),
          "comp_air":(5,8), "comp_volts":(207,253), "comp_amps":(2,10),
          "suc_volts":(207,253), "suc_amps":(2,8), "suc_vac":(12,22), "suc_temp":(1,70)}
ZERO = {k: 0 for k in LIMITS}
dev, valve, logged = {}, {}, {}

def state(b, r):
    d, now = dev.get((b, r)), time.time()
    live = bool(d) and now - d["t"] < 10
    v = {**ZERO, **d["v"]} if live else dict(ZERO)
    bad = []
    if live:
        for k, (lo, hi) in LIMITS.items():
            if k not in d["v"]: continue
            motor = {"suc_amps":"suc_amps", "suc_vac":"suc_amps", "comp_amps":"comp_amps"}.get(k)
            if motor and v[motor] < 0.1 and motor in d["v"]: continue   # motor off: not a fault
            if not lo <= v[k] <= hi: bad.append(k)
    return {"live":live, "v":v, "has":list(d["v"]) if live else [], "bad":bad,
            "sim":live and d["sim"], "valve":live and d["valve"],
            "hist":d["hist"] if live else []}

class H(BaseHTTPRequestHandler):
    def send(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/": return self.send(200, PAGE, "text/html")
        if u.path == "/api/status":
            out = {}
            for (b, r) in list(dev):
                s = state(b, r)
                if s["live"]: out[f"{b}|{r}"] = "bad" if s["bad"] else "ok"
            return self.send(200, json.dumps({"branches":BRANCHES, "status":out, "limits":LIMITS}))
        if u.path == "/api/clinic":
            try: return self.send(200, json.dumps(state(q["b"][0], int(q["r"][0]))))
            except Exception: return self.send(400, "{}")
        self.send(404, "{}")

    def do_POST(self):
        try:
            m = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 2000)))
            b, r = str(m["branch"]), int(m["room"])
            assert b in BRANCHES and 1 <= r <= BRANCHES[b]
        except Exception: return self.send(400, "{}")
        now, k = time.time(), (b, r)
        if self.path == "/api/valve":                       # from the browser
            if self.headers.get("X-Pin") != PIN: return self.send(403, "{}")
            if m.get("open"):
                start, until = valve.get(k, (now, 0))
                if until < now: start = now                 # new press
                valve[k] = (start, min(now + 1.5, start + MAX_OPEN))
            else: valve.pop(k, None)
            return self.send(200, "{}")
        if self.path == "/api/data" and self.headers.get("X-Key") == KEY:   # from ESP32
            try: v = {x: round(float(m[x]), 2) for x in LIMITS if x in m}
            except Exception: return self.send(400, "{}")
            hist = dev.get(k, {}).get("hist", [])
            if not hist or now - hist[-1]["t"] >= 2:
                hist = (hist + [{"t":now, **v}])[-60:]
            dev[k] = {"t":now, "v":v, "hist":hist, "sim":bool(m.get("simulated")), "valve":bool(m.get("valve"))}
            if now - logged.get(k, 0) >= 30:
                logged[k] = now
                with open("readings.csv", "a", newline="") as f:
                    csv.writer(f).writerow([time.strftime("%F %T"), b, r, json.dumps(v), bool(m.get("simulated"))])
            return self.send(200, "1" if valve.get(k, (0, 0))[1] > now else "0", "text/plain")
        self.send(403, "{}")

    def log_message(self, *a): pass

PAGE = r"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dental Equipment Monitoring</title><style>
body{margin:0;display:flex;min-height:100vh;background:#0b1222;color:#e8eefc;font:15px system-ui}
nav{width:220px;background:#151d30;padding:14px;flex:none}nav h3{color:#8b97b3;font-size:13px}
nav div{padding:8px;border-radius:8px;cursor:pointer;display:flex;justify-content:space-between}
nav .sub{padding-left:26px}nav .sel{background:#2a3350;color:#f5b942}
i{width:11px;height:11px;border-radius:50%;background:#56607a;display:inline-block}i.ok{background:#14d687}i.bad{background:#f5a623}
main{flex:1;padding:14px;min-width:0}header,section{background:#151e33;border:1px solid #27324d;border-radius:12px;padding:14px;margin-bottom:14px}
header{display:flex;gap:12px;justify-content:space-between;flex-wrap:wrap}
h2{margin:0 0 10px;font-size:18px;display:flex;align-items:center;gap:10px}h2 svg{width:40px;height:40px;fill:none;stroke:#4ea8ff;stroke-width:2.5}
.g{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
.t{background:#0f172a;border-radius:10px;padding:10px;text-align:center}.t b{font-size:30px;display:block}
.tag{font-size:13px;padding:3px 10px;border-radius:6px;background:#333d57;margin-left:auto}
.tag.ok{background:#0f7a50}.tag.bad{background:#a8620a}
canvas{width:100%;height:110px}.gauge{width:170px}
#vb{width:130px;height:130px;border-radius:14px;border:2px solid #4ea8ff;background:#1d5fa8;color:#fff;font:600 15px system-ui;cursor:pointer;touch-action:none;user-select:none}
#vb.on{background:#14a86b}#vb:disabled{opacity:.4;cursor:default}
@media(max-width:700px){body{display:block}nav{width:auto}}</style>
<nav><h3>BRANCHES &amp; CLINICS</h3><div id="side" style="display:block;padding:0"></div></nav>
<main><header><b id="title">Select a branch, then a clinic</b><span id="live" class="tag">-</span></header><div id="dash" hidden></div></main>
<script>
let B={},S={},L={},open=null,sel=null,pin="",timer=null;
const $=id=>document.getElementById(id);
const N={chair_air:["Air pressure","bar",10],chair_water:["Water pressure","bar",5],comp_air:["Tank air pressure","bar",10],
comp_volts:["Voltage","V"],comp_amps:["Current","A"],suc_volts:["Voltage","V"],suc_amps:["Current","A"],suc_vac:["Suction power","kPa"],suc_temp:["Motor temperature","\u00b0C"]};
const EQ=[["chair","Dental Chair",'<path d="M6 8l7 19h15l10-9M19 27v10M10 38h22M28 27l12 3"/>',["chair_air","chair_water"],1],
["comp","Air Compressor",'<rect x="3" y="21" width="34" height="14" rx="7"/><circle cx="15" cy="13" r="7"/><path d="M9 35v5M31 35v5"/>',["comp_air","comp_volts","comp_amps"]],
["suc","Suction Motor",'<circle cx="20" cy="23" r="13"/><circle cx="20" cy="23" r="4"/><path d="M20 10V3h15"/>',["suc_volts","suc_amps","suc_vac","suc_temp"]]];
function build(){
$("dash").innerHTML=EQ.map(([e,name,icon,keys,gauge])=>`<section><h2><svg viewBox="0 0 42 42">${icon}</svg>${name}<span class="tag" id="s_${e}"></span></h2><div class="g">`+
keys.map(k=>`<div class="t">${N[k][0]} (${N[k][1]})`+(gauge||k=="comp_air"?
`<br><svg class="gauge" viewBox="0 0 120 100"><path id="a_${k}" d="M25 85A45 45 0 1 1 95 85" fill="none" stroke="#27324d" stroke-width="10"/><path id="p_${k}" d="M25 85A45 45 0 1 1 95 85" fill="none" stroke="#14d687" stroke-width="10" pathLength="100"/><text id="v_${k}" x="60" y="62" text-anchor="middle" fill="#fff" font-size="24">0</text></svg><div id="m_${k}"></div>`:
`<b id="v_${k}">0</b><div id="m_${k}"></div><canvas id="c_${k}" width="300" height="110"></canvas>`)+`</div>`).join("")+
(e=="comp"?`<div class="t">Wet air / vent solenoid valve<br><br><button id="vb">HOLD<br>to open</button><div id="vs">CLOSED</div></div>`:"")+`</div></section>`).join("");
const b=$("vb");
b.onpointerdown=ev=>{if(!pin)pin=prompt("Valve PIN")||"";else{b.setPointerCapture(ev.pointerId);press()}};
b.onpointerup=b.onpointercancel=b.onlostpointercapture=release;window.onblur=release;
b.oncontextmenu=ev=>ev.preventDefault()}
async function send(o){const r=await fetch("/api/valve",{method:"POST",headers:{"X-Pin":pin},body:JSON.stringify({branch:sel[0],room:sel[1],open:o})});if(r.status==403){pin="";release();alert("Wrong PIN")}}
function press(){release();send(true);timer=setInterval(()=>send(true),500)}
function release(){if(timer){clearInterval(timer);timer=null;send(false)}}
function side(){$("side").innerHTML="";for(const[b,n]of Object.entries(B)){
const h=document.createElement("div");h.innerHTML=`<span>${open==b?"\u25be":"\u25b8"} ${b} (${n})</span>`;h.onclick=()=>{open=open==b?null:b;side()};$("side").append(h);
if(open==b)for(let r=1;r<=n;r++){const d=document.createElement("div");d.className="sub"+(sel&&sel[0]==b&&sel[1]==r?" sel":"");
d.innerHTML=`<span>Clinic ${String(r).padStart(2,"0")}</span><i class="${S[b+"|"+r]||""}"></i>`;
d.onclick=()=>{release();sel=[b,r];$("dash").hidden=false;$("title").textContent=`Dental Equipment Monitoring \u2014 ${b} \u2014 Clinic ${String(r).padStart(2,"0")}`;side();clinic()};$("side").append(d)}}}
function chart(k,h){const c=$("c_"+k),x=c.getContext("2d");x.clearRect(0,0,300,110);
const max=Math.max(L[k][1]*1.2,...h.map(p=>p[k]||0));x.strokeStyle="#27324d";x.strokeRect(0,0,300,110);
x.strokeStyle="#35d0c0";x.lineWidth=2;x.beginPath();h.forEach((p,i)=>x.lineTo(i*300/59,105-(p[k]||0)/max*100));x.stroke()}
async function clinic(){if(!sel)return;const want=sel;
const d=await(await fetch(`/api/clinic?b=${encodeURIComponent(sel[0])}&r=${sel[1]}`)).json();if(want!=sel)return;
$("live").textContent=(d.live?(d.sim?"SIMULATED DATA":"Live"):"NO DATA")+" \u00b7 "+new Date().toLocaleTimeString();$("live").className="tag"+(d.live?" ok":"");
for(const[e,,,keys]of EQ){const got=keys.filter(k=>d.has.includes(k)),bad=got.some(k=>d.bad.includes(k));
const s=$("s_"+e);const part=got.length<keys.length;s.textContent=!got.length?"NO DATA":bad?"ABNORMAL":part?"PARTIAL DATA":"NORMAL";s.className="tag "+(bad?"bad":got.length&&!part?"ok":"");
for(const k of keys){$("v_"+k).textContent=d.v[k];const has=d.has.includes(k),low=d.bad.includes(k);
$("m_"+k).textContent=!has?"No data":low?"\u26a0 Abnormal":"Normal";$("m_"+k).style.color=!has?"#8b97b3":low?"#f5a623":"#14d687";
if($("p_"+k)){$("p_"+k).style.strokeDasharray=Math.min(100,d.v[k]/N[k][2]*100)+" 100";$("p_"+k).style.stroke=low?"#f5a623":"#14d687"}else chart(k,d.hist)}}
$("vb").disabled=!d.live;if(!d.live)release();$("vb").classList.toggle("on",d.valve);$("vs").textContent=!d.live?"No device":d.valve?"OPEN (device)":"CLOSED"}
async function status(){const d=await(await fetch("/api/status")).json();B=d.branches;L=d.limits;const changed=JSON.stringify(S)!=JSON.stringify(d.status);S=d.status;if(changed||!$("side").children.length)side()}
build();status();setInterval(status,3000);setInterval(clinic,1000);
</script>"""

print(f"Dashboard: http://localhost:{PORT}")
ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
