"""Inline HTML pages: seller log + WhatsApp-style chat simulator.

Kept dependency-free (no template engine) so the demo runs offline.
"""

SELLER_LOG_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago — Seller Log</title>
<style>
 body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:900px;padding:0 1rem;background:#f6f7f4;color:#1c2b21}
 h1{color:#075e54} .card{background:#fff;border-radius:12px;padding:1rem 1.2rem;margin:1rem 0;box-shadow:0 1px 4px #0002}
 .badge{display:inline-block;background:#dcf8c6;border-radius:8px;padding:.1rem .5rem;font-size:.85em}
 .flag{background:#fde2e2}.ok{background:#dcf8c6}
 .msg{margin:.35rem 0}.buyer{text-align:right}.bubble{display:inline-block;padding:.45rem .7rem;border-radius:10px;max-width:80%;white-space:pre-wrap;text-align:left}
 .buyer .bubble{background:#dcf8c6}.maishago .bubble{background:#eef1ee}
 table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:.4rem;text-align:left}
</style></head><body>
<h1>🛍️ MaiShago — Seller Log</h1>
<p>Conversations, agreed prices and payment verdicts. <a href="/monitor">Seller monitor →</a> · <a href="/demo">Open chat simulator →</a></p>
<div id="orders"></div><div id="convs">Loading…</div>
<script>
const fmt=n=>n==null?"—":"₦"+Number(n).toLocaleString();
async function load(){
 const d=await (await fetch("/api/conversations")).json();
 document.getElementById("orders").innerHTML = d.orders.length ?
  `<div class="card"><h2>Payment checks</h2><table><tr><th>Buyer</th><th>Product</th><th>Agreed</th><th>Verdict</th><th>Alert ref</th></tr>`+
  d.orders.map(o=>`<tr><td>${o.buyer_id}</td><td>${o.product}</td><td>${fmt(o.agreed_price)}</td>
   <td><span class="badge ${o.verdict==="VERIFIED"?"ok":"flag"}">${o.verdict}</span></td><td>${o.alert_reference||"—"}</td></tr>`).join("")+
  `</table></div>` : "";
 document.getElementById("convs").innerHTML = d.conversations.length ?
  d.conversations.map(c=>`<div class="card"><h2>${c.buyer_id}
   <span class="badge">${c.state}</span></h2>
   <p>Product: <b>${c.product||"—"}</b> · Current price: ${fmt(c.current_offer)}
   · Agreed: <b>${fmt(c.agreed_price)}</b> · Ref: ${c.reference||"—"} · Language: ${c.language||"—"}</p>
   ${c.seller_notifications.map(n=>`<p class="badge ok">${n}</p>`).join("")}
   ${c.history.map(m=>`<div class="msg ${m.role}"><span class="bubble">${m.text}</span></div>`).join("")}
   </div>`).join("")
  : "<div class='card'>No conversations yet. Try the <a href='/demo'>chat simulator</a>.</div>";
}
load(); setInterval(load, 5000);
</script></body></html>"""

DEMO_CHAT_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago — Demo Chat</title>
<style>
 body{font-family:system-ui,sans-serif;margin:0;background:#e5ddd5;display:flex;justify-content:center}
 #phone{width:min(430px,100vw);height:100dvh;display:flex;flex-direction:column;background:#ece5dd}
 header{background:#075e54;color:#fff;padding:.8rem 1rem}
 header b{font-size:1.1rem} header small{display:block;opacity:.85}
 #chat{flex:1;overflow-y:auto;padding:1rem;display:flex;flex-direction:column;gap:.5rem}
 .bubble{max-width:82%;padding:.55rem .75rem;border-radius:10px;white-space:pre-wrap;box-shadow:0 1px 2px #0002}
 .buyer{align-self:flex-end;background:#dcf8c6}.maishago{align-self:flex-start;background:#fff}
 .note{align-self:center;background:#fdf3c6;font-size:.85em;text-align:center}
 #bar{display:flex;gap:.5rem;padding:.6rem;background:#f0f0f0}
 #msg{flex:1;border:none;border-radius:20px;padding:.7rem 1rem;font-size:1rem}
 button{background:#075e54;color:#fff;border:none;border-radius:50%;width:46px;height:46px;font-size:1.1rem;cursor:pointer;display:inline-flex;align-items:center;justify-content:center}
 .ic{width:18px;height:18px;flex:none;vertical-align:-3px} .ic-send{width:20px;height:20px}
 header .ic{color:#8ff5bd} #quick button:hover{background:#0e6b5c} button:focus-visible{outline:3px solid #25d366;outline-offset:2px}
 #cta{padding:.55rem .8rem;background:#fff8e1;color:#5d4037;font-size:.86rem;text-align:center;border-bottom:1px solid #0001}
 #quick{padding:.4rem .6rem;background:#f0f0f0;display:flex;gap:.4rem;flex-wrap:wrap}
 #quick button{width:auto;height:auto;border-radius:16px;padding:.35rem .7rem;font-size:.85rem;background:#128c7e}
</style></head><body>
<div id="phone">
 <header><b><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.43 8.73C5.48 7.87 5.87 7.5 6.73 7.5h10.54c.86 0 1.25.37 1.3 1.23l.46 8.17c.15 2.7-.94 3.85-3.63 3.85H8.6c-2.69 0-3.78-1.15-3.63-3.85l.46-8.17Z"/><path d="M8.75 7.5V6.25a3.25 3.25 0 0 1 6.5 0V7.5"/></svg> MaiShago</b><small>online — haggles for you, holds your floor, verifies payment before release · <a href="/monitor" style="color:#c8f7d4">open seller monitor</a></small></header>
 <div id="chat"></div>
 <div id="cta"><b>Try a haggle in 10 seconds</b> — tap a starter below. No screenshot releases goods: payment must verify first.</div>
 <div id="quick">
  <button onclick="quick(this)">How much are the sneakers?</button>
  <button onclick="quick(this)">I can pay 30k</button>
  <button onclick="quick(this)">I need 10 Ankara fabrics</button>
  <button onclick="quick(this)">35k is my last price</button>
  <button onclick="quick(this)">Let's do 38k</button>
  <button onclick="quick(this)">Okay, 39,500. I will pay now</button>
  <button onclick="quick(this)">Abeg, how much be the sneakers?</button>
  <button onclick="quick(this)">Sannu, nawa ne sneakers din?</button>
  <button onclick="payVA(9500)">Pay ₦9,500 to virtual account</button>
  <button onclick="payVA()">Pay exact amount to virtual account</button>
  <button onclick="sendFake()">Send fake alert</button>
  <button onclick="sendReal()">Send correct alert</button>
  <button onclick="resetChat()"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19.05 14.56A7.5 7.5 0 1 1 17.3 6.7l1.66 1.66"/><path d="M19.43 3.82v3.05c0 1.36-.59 1.95-1.95 1.95h-3.05"/></svg> Reset demo</button>
 </div>
 <div id="bar"><input id="msg" placeholder="Type a message…" autocomplete="off">
 <button onclick="send()" aria-label="Send message"><svg class="ic ic-send" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19.54 6.5c1.02-2.45.41-3.06-2.04-2.04L7.41 8.66C4.32 9.95 4.33 11.03 7.43 12.27l2.6 1.04c.36.14.56.34.7.7l1.04 2.6c1.24 3.1 2.32 3.11 3.61.02l3.16-10.13Z"/><path d="M11.25 12.75 15.5 8.5"/></svg></button></div>
</div>
<script>
let buyerId = "demo-" + Math.random().toString(36).slice(2,9);
const chat = document.getElementById("chat"), input = document.getElementById("msg");
function add(text, cls){const d=document.createElement("div");d.className="bubble "+cls;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;}
function stamp(){const d=new Date(),p=n=>String(n).padStart(2,"0");
 return `${p(d.getDate())}/${p(d.getMonth()+1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;}
async function post(message){
 add(message,"buyer");
 const r = await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({buyer_id:buyerId,message,expected_sender:"Chinedu Okafor"})});
 const d = await r.json();
 add(d.reply,"maishago");
 if(d.seller_notification) add("📩 Seller notification: "+d.seller_notification,"note");
}
function send(){const v=input.value.trim();if(!v)return;input.value="";post(v);}
function quick(b){post(b.textContent);}
async function payVA(amount){
 add(amount ? `Transferring ₦${amount.toLocaleString()} to the virtual account…`
            : "Transferring the exact amount to the virtual account…","buyer");
 const r = await fetch("/api/simulate-payment",{method:"POST",
  headers:{"Content-Type":"application/json"},
  body:JSON.stringify({buyer_id:buyerId,amount:amount||null})});
 const d = await r.json();
 add(d.reply,"maishago");
 if(d.seller_notification) add("📩 Seller notification: "+d.seller_notification,"note");
}
function sendFake(){post(`Credit Alert: ₦9,500.00 received from EMEKA FRAUD via GTBank on ${stamp()}. Ref: FTFAKE${Date.now()}`);}
function sendReal(){post(`Credit Alert: ₦39,500.00 received from CHINEDU OKAFOR via GTBank on ${stamp()}. Ref: FT${Date.now()}`);}
function resetChat(){buyerId="demo-"+Math.random().toString(36).slice(2,9);chat.innerHTML="";greet();}
function greet(){add("Welcome! This is MaiShago. Ask me for a price — try the buttons below, or type your own haggle. I reply in English unless you write in Pidgin, Hausa, Yoruba or Igbo.","maishago");}
input.addEventListener("keydown",e=>{if(e.key==="Enter")send();});
greet();
</script></body></html>"""


MONITOR_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago — Seller Monitor</title>
<style>
 *{box-sizing:border-box} body{font-family:system-ui,-apple-system,sans-serif;margin:0;background:#0b1f17;color:#eafff2}
 header{position:sticky;top:0;z-index:5;background:linear-gradient(90deg,#075e54,#0b3d2e);padding:1rem 1.4rem;display:flex;flex-wrap:wrap;gap:.8rem;align-items:center;justify-content:space-between;box-shadow:0 4px 24px #0008}
 h1{margin:0;font-size:1.5rem} .sub{opacity:.85;font-size:.9rem}
 .live{display:inline-flex;align-items:center;gap:.45rem;background:#0005;border:1px solid #25d36666;padding:.4rem .8rem;border-radius:999px;font-weight:700}
 .dot{width:10px;height:10px;border-radius:50%;background:#25d366;animation:pulse 1.4s infinite}
 @keyframes pulse{0%{box-shadow:0 0 0 0 #25d36688}70%{box-shadow:0 0 0 9px transparent}100%{box-shadow:0 0 0 0 transparent}}
 a{color:#8ff5bd} button{background:#25d366;color:#06351f;border:0;border-radius:999px;padding:.5rem 1rem;font-weight:800;cursor:pointer}
 main{max-width:1280px;margin:0 auto;padding:1.2rem}
 .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:1rem;margin-bottom:1.2rem}
 .kpi{background:linear-gradient(160deg,#123c2a,#0e2c1f);border:1px solid #25d36633;border-radius:18px;padding:1.1rem;box-shadow:0 8px 28px #0006}
 .kpi .label{font-size:.8rem;text-transform:uppercase;letter-spacing:.08em;opacity:.75}
 .kpi .value{font-size:2rem;font-weight:900;margin:.25rem 0} .kpi .note{opacity:.8;font-size:.88rem}
 .kpi.gold .value{color:#ffd54d}.kpi.red .value{color:#ff8a80}.kpi.green .value{color:#69f0ae}
 .grid{display:grid;grid-template-columns:1.65fr 1fr;gap:1.2rem}@media(max-width:900px){.grid{grid-template-columns:1fr}}
 section{background:#102a1e;border:1px solid #ffffff1c;border-radius:18px;padding:1.1rem;margin-bottom:1.2rem}
 h2{margin:.1rem 0 1rem;font-size:1.15rem}
 .card{background:#f7fff9;color:#173324;border-radius:14px;padding:1rem;margin:.8rem 0;box-shadow:0 4px 16px #0005}
 .row{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;justify-content:space-between}
 .badge{display:inline-block;border-radius:999px;padding:.18rem .6rem;font-size:.78rem;font-weight:800;background:#dcf8c6;color:#075e54}
 .badge.lang{background:#e3f2fd;color:#0d47a1}.badge.flagged{background:#fde2e2;color:#b71c1c}
 .badge.verified{background:#c8f7d4;color:#14532d}.badge.va_issued{background:#fff3cd;color:#7a5200}
 .badge.negotiating{background:#ede7f6;color:#4527a0}
 .prices{display:grid;grid-template-columns:repeat(auto-fit,minmax(105px,1fr));gap:.6rem;margin:.8rem 0}
 .price{background:#eef6f0;border-radius:10px;padding:.55rem}.price small{display:block;opacity:.65;text-transform:uppercase;font-size:.68rem;letter-spacing:.05em}
 .price b{font-size:1.05rem}.floor b{color:#b71c1c}.agreed b{color:#087f3f}
 .bar{height:10px;background:#dce8df;border-radius:99px;overflow:hidden}.bar i{display:block;height:100%;background:linear-gradient(90deg,#ffb300,#25d366);border-radius:99px;transition:width .6s}
 .barlabels{display:flex;justify-content:space-between;font-size:.75rem;opacity:.7;margin-top:.25rem}
 .va{font-family:ui-monospace,monospace;background:#102a1e;color:#8ff5bd;border-radius:10px;padding:.6rem .8rem;margin-top:.6rem;word-break:break-all}
 .event{display:flex;gap:.7rem;padding:.65rem .2rem;border-bottom:1px solid #ffffff1a;font-size:.92rem}
 .event time{opacity:.6;white-space:nowrap;font-size:.8rem;padding-top:.15rem}
 .event.alert{color:#ffb3ab}.event.ok{color:#a7f3c5}
 .empty{opacity:.75;padding:1rem}.release{background:#14532d;border:1px solid #25d366;border-radius:12px;padding:.8rem 1rem;margin:.6rem 0;font-weight:700}

 /* Adapted (static CSS/JS, no React) from affectUI free MIT components:
    Tool Call Card, Decision Inbox, Progress Tracker, Thinking Loader.
    Source: github.com/flohoeller/affectui (MIT). Patterns only, MaiShago styles. */
 .shine{color:transparent;background:linear-gradient(90deg,#eafff2 38%,#8ff5bd 50%,#eafff2 62%) 100% 0/300% 100% no-repeat;-webkit-background-clip:text;background-clip:text;animation:sweep 1.8s linear infinite}
 @keyframes sweep{to{background-position:0% 0}}
 @keyframes pop{0%{transform:scale(.6);opacity:0}60%{transform:scale(1.15)}100%{transform:scale(1);opacity:1}}
 @keyframes draw{to{stroke-dashoffset:0}}
 @keyframes fadein{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
 .card{animation:fadein .45s ease both}
 /* Progress Tracker: deal steps */
 .steps{display:flex;gap:.35rem;flex-wrap:wrap;margin:.7rem 0 .2rem;padding:0;list-style:none}
 .steps li{display:flex;align-items:center;gap:.35rem;font-size:.78rem;font-weight:700;color:#7a8a80;background:#eef6f0;border-radius:999px;padding:.28rem .6rem}
 .steps li.done{color:#14532d;background:#c8f7d4}
 .steps li.now{color:#7a5200;background:#fff3cd;box-shadow:inset 0 0 0 1px #ffd54d}
 .steps .tick{width:15px;height:15px;border-radius:50%;background:#25d366;display:inline-flex;align-items:center;justify-content:center;animation:pop .45s cubic-bezier(.34,1.56,.64,1) both}
 .steps .tick svg{width:9px;height:9px}.steps .tick path{stroke:#fff;stroke-width:2;fill:none;stroke-dasharray:1;stroke-dashoffset:1;animation:draw .36s ease .12s forwards}
 .bar i{position:relative;overflow:hidden}
 /* Tool Call Card: payment verification one-liner */
 .toolcall{border:1px solid #d7e8dc;border-radius:12px;overflow:hidden;margin-top:.6rem}
 .toolcall .head{display:flex;gap:.6rem;align-items:center;padding:.65rem .8rem;background:#f2faf4;font-weight:800}
 .toolcall[data-status="flagged"] .head{background:#fde2e2;color:#b71c1c}
 .toolcall[data-status="verified"] .head{background:#c8f7d4;color:#14532d}
 .toolcall .glyph{width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;background:#075e54;color:#fff;flex:none;animation:pop .45s cubic-bezier(.34,1.56,.64,1) both}
 .toolcall[data-status="flagged"] .glyph{background:#b71c1c}
 .toolcall .meta{margin-left:auto;font-size:.78rem;opacity:.7;font-variant-numeric:tabular-nums}
 .toolcall .va{margin:0;border-radius:0}
 /* Decision Inbox: release / hold decisions */
 .inbox{background:#102a1e;border:1px solid #25d36655;border-radius:18px;padding:1rem 1.1rem;margin-bottom:1.2rem}
 .inbox h2{margin:0 0 .6rem}.inbox .item{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;justify-content:space-between;background:#f7fff9;color:#173324;border-radius:12px;padding:.7rem .9rem;margin:.5rem 0;animation:fadein .4s ease both}
 .inbox .item.hold{background:#fde2e2;color:#7f1d1d}
 .inbox .clear{opacity:.85;padding:.4rem 0}
 @media(prefers-reduced-motion:reduce){*{animation-duration:1ms!important;animation-iteration-count:1!important}}
 footer{opacity:.65;text-align:center;padding:1rem;font-size:.85rem}
 /* Neat Icons (free set, neaticons.com) inline SVG + CTA.gallery action-first
    copy pattern + The Internet Designs dashboard hierarchy. Inspiration only;
    icons used in-app, set not redistributed. */
 .ic{width:18px;height:18px;flex:none;vertical-align:-3px}
 h1 .ic{width:24px;height:24px;color:#8ff5bd} h2{display:flex;align-items:center;gap:.5rem} h2 .ic{color:#25d366}
 .kpi .label{display:flex;align-items:center;gap:.45rem}
 .chip{display:inline-flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:9px;background:#25d36622;color:#69f0ae}
 .kpi.gold .chip{background:#ffd54d22;color:#ffd54d}.kpi.red .chip{background:#ff8a8022;color:#ff8a80}
 button:hover{background:#4be38a} button:focus-visible,a:focus-visible{outline:3px solid #8ff5bd;outline-offset:2px}
 .cta-note{font-size:.78rem;opacity:.8;text-align:right}
</style></head><body>
<header>
 <div><h1><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.43 8.73C5.48 7.87 5.87 7.5 6.73 7.5h10.54c.86 0 1.25.37 1.3 1.23l.46 8.17c.15 2.7-.94 3.85-3.63 3.85H8.6c-2.69 0-3.78-1.15-3.63-3.85l.46-8.17Z"/><path d="M8.75 7.5V6.25a3.25 3.25 0 0 1 6.5 0V7.5"/></svg> MaiShago — Seller Monitor</h1>
 <div class="sub">Live haggles · floor protected in code · fake alerts blocked · <a href="/demo">chat simulator</a> · <a href="/">seller log</a></div></div>
 <div style="display:flex;gap:.6rem;align-items:center;flex-wrap:wrap">
  <span class="live"><span class="dot"></span> <span class="shine">MaiShago working</span> · LIVE · refresh <span id="count">10</span>s</span>
  <span><button onclick="seed()">Load demo data — see a verified sale</button><div class="cta-note">Seeded demo only · no real money moves</div></span>
 </div>
</header>
<main>
 <div class="kpis" id="kpis"><div class="kpi"><div class="label">Loading</div><div class="value">…</div></div></div>
 <div id="release"></div>
 <div class="grid">
  <div>
   <section><h2><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.55C3 5.37 4.37 4 7.55 4h8.9C19.64 4 21 5.37 21 8.55v4.9c0 3.19-1.36 4.55-4.55 4.55H9.46c-.32 0-.58.06-.87.21L4.88 20.06C3.56 20.72 3 20.37 3 18.9V8.55Z"/><path d="M7.5 9h9M7.5 13H13"/></svg> Active &amp; recent haggles</h2><div id="haggles" class="empty">Loading…</div></section>
   <section><h2><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.75 6.45C2.75 5.08 3.33 4.5 4.7 4.5h10.1c1.36 0 1.95.58 1.95 1.95V7.75h2.55c1.36 0 1.95.59 1.95 1.95v6.37c0 2.22-.96 3.18-3.18 3.18H5.93c-2.22 0-3.18-.96-3.18-3.18V6.45Z"/><path d="M2.75 7.75h14M21.25 11.5H18c-.77 0-1.25.53-1.25 1.75s.48 1.75 1.25 1.75h3.25"/></svg> Payments — virtual accounts &amp; verdicts</h2><div id="payments" class="empty">Loading…</div></section>
  </div>
  <section><h2><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12h4l2.5-6 4 12L16 12h5"/></svg> Recent events &amp; alerts</h2><div id="events" class="empty">Loading…</div></section>
 </div>
</main>
<footer>Offline demo surface — mock virtual-account provider, no real bank or external API. Updated <span id="updated">—</span></footer>
<script>
const fmt=n=>n==null?"—":"₦"+Number(n).toLocaleString();
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const langName={pidgin:"Pidgin",hausa:"Hausa",yoruba:"Yoruba",igbo:"Igbo",english:"English"};
const IC={wallet:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.75 6.45C2.75 5.08 3.33 4.5 4.7 4.5h10.1c1.36 0 1.95.58 1.95 1.95V7.75h2.55c1.36 0 1.95.59 1.95 1.95v6.37c0 2.22-.96 3.18-3.18 3.18H5.93c-2.22 0-3.18-.96-3.18-3.18V6.45Z"/><path d="M2.75 7.75h14M21.25 11.5H18c-.77 0-1.25.53-1.25 1.75s.48 1.75 1.25 1.75h3.25"/></svg>',chat:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.55C3 5.37 4.37 4 7.55 4h8.9C19.64 4 21 5.37 21 8.55v4.9c0 3.19-1.36 4.55-4.55 4.55H9.46c-.32 0-.58.06-.87.21L4.88 20.06C3.56 20.72 3 20.37 3 18.9V8.55Z"/><path d="M7.5 9h9M7.5 13H13"/></svg>',clock:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9.25"/><path d="M12 7v5l3.5 2"/></svg>',shield:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.75 11.5V7.29c0-1.25.5-1.98 1.68-2.43l4.65-1.76c.64-.25 1.2-.25 1.84 0l4.65 1.76c1.18.45 1.68 1.18 1.68 2.43V11.5c0 4.75-3.5 8.25-7.25 9.75C8.25 19.75 4.75 16.25 4.75 11.5Z"/></svg>',check:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9.25"/><path d="M7.75 11.75l2.17 2.17c.58.58 1.08.58 1.66 0l4.67-4.67"/></svg>',inbox:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.05C3 4.87 4.37 3.5 7.55 3.5h8.9C19.64 3.5 21 4.87 21 8.05v7.9c0 3.18-1.36 4.55-4.55 4.55h-8.9C4.37 20.5 3 19.13 3 15.95V8.05Z"/><path d="M3 13.5h3.76c.52 0 .85.19 1.12.63l.74 1.24c.27.44.6.63 1.12.63h4.52c.52 0 .85-.19 1.12-.63l.74-1.24c.27-.44.6-.63 1.12-.63H21"/></svg>',alert:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.75 6.91c1.57-2.74 2.93-2.74 4.5 0l5.01 8.69c1.57 2.73.89 3.9-2.26 3.9H7c-3.15 0-3.83-1.17-2.26-3.9l5.01-8.69Z"/><path d="M12 9v4"/><circle cx="12" cy="16.25" r="1" fill="currentColor"/></svg>',user:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="3.75"/><path d="M4.5 20c1.2-3.2 4-4.75 7.5-4.75S18.3 16.8 19.5 20"/></svg>',bag:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.43 8.73C5.48 7.87 5.87 7.5 6.73 7.5h10.54c.86 0 1.25.37 1.3 1.23l.46 8.17c.15 2.7-.94 3.85-3.63 3.85H8.6c-2.69 0-3.78-1.15-3.63-3.85l.46-8.17Z"/><path d="M8.75 7.5V6.25a3.25 3.25 0 0 1 6.5 0V7.5"/></svg>',lock:'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 14.55C4 11.37 5.37 10 8.55 10h6.9C18.64 10 20 11.37 20 14.55v1.9c0 3.19-1.36 4.55-4.55 4.55h-6.9C5.37 21 4 19.64 4 16.45v-1.9Z"/><path d="M8.5 10V6.5a3.5 3.5 0 0 1 7 0V10M12 14.5v2"/></svg>'};
const buyerName=id=>esc(id.replace(/^demo-monitor-/,"").replace(/^demo-/,"demo · "));

function dealSteps(h){
 const steps=[["Asking",!!h.asking_price],["Haggling",h.rounds>0||!!h.last_buyer_offer],
  ["Agreed",!!h.agreed_price],["Account issued",!!h.virtual_account],
  ["Verified",h.payment_status==="verified"]];
 let now=steps.findIndex(x=>!x[1]); if(now<0)now=steps.length;
 return `<ol class="steps" aria-label="Deal progress">`+steps.map((x,i)=>
  `<li class="${x[1]?"done":i===now?"now":""}">${x[1]?'<span class="tick"><svg viewBox="0 0 12 12"><path pathLength="1" d="M2 6.5 4.8 9 10 3"/></svg></span>':""}${x[0]}</li>`).join("")+"</ol>";
}
function haggleCard(h){
 const pct=(h.asking_price&&h.current_offer)?Math.max(4,Math.min(100,100*(h.asking_price-h.current_offer)/Math.max(1,h.asking_price-h.floor_price))):4;
 return `<article class="card"><div class="row"><b>${IC.user} ${buyerName(h.buyer_id)}</b>
  <span><span class="badge lang">${esc(langName[h.language]||h.language)}</span>
  <span class="badge ${esc(h.payment_status)}">${esc(h.payment_label)}</span></span></div>
  <div style="margin-top:.35rem">${IC.bag} <b>${h.quantity>1?h.quantity+" x ":""}${esc(h.product||"—")}</b> · state: ${esc(h.state)} · rounds: ${h.rounds}${h.reference?" · ref "+esc(h.reference):""}</div>
  <div class="prices">
   <div class="price"><small>Asking</small><b>${fmt(h.asking_price)}</b></div>
   <div class="price"><small>Buyer last offer</small><b>${fmt(h.last_buyer_offer)}</b></div>
   <div class="price"><small>MaiShago current</small><b>${fmt(h.current_offer)}</b></div>
   <div class="price floor"><small>${IC.lock} Seller floor</small><b>${fmt(h.floor_price)}</b></div>
   <div class="price agreed"><small>Agreed</small><b>${fmt(h.agreed_price)}</b></div>
  </div>
  ${dealSteps(h)}
  <div class="bar"><i style="width:${pct}%"></i></div>
  <div class="barlabels"><span>asking ${fmt(h.asking_price)}</span><span>concession progress</span><span>floor ${fmt(h.floor_price)} — never breached</span></div>
 </article>`;}
function paymentCard(h){
 const va=h.virtual_account;
 return `<article class="card"><div class="row"><b>${buyerName(h.buyer_id)} — ${esc(h.product||"")}</b>
 <span class="badge ${esc(h.payment_status)}">${esc(h.payment_label)}</span></div>
 <div style="margin-top:.4rem">Agreed <b>${fmt(h.agreed_price)}</b> · ref ${esc(h.reference||"—")} · verdict ${esc(h.latest_verdict||"pending")}</div>
 <div class="toolcall" data-status="${esc(h.payment_status)}"><div class="head"><span class="glyph">${h.payment_status==="verified"?"✓":h.payment_status==="flagged"?"!":"◷"}</span><span>verify_payment · ${esc(h.latest_verdict||"pending")}</span><span class="meta">${esc(h.reference||"")}</span></div>
 ${va?`<div class="va">${IC.wallet} ${esc(va.bank_name)}<br>Account: <b>${esc(va.account_number)}</b> · exact amount ${fmt(va.amount)} · status ${esc(va.status)} · attempts ${va.attempts}</div>`:`<div class="va">No virtual account issued yet — exact-amount account appears after agreement.</div>`}</div>
 ${h.seller_notifications.map(n=>`<div class="release" style="color:#eafff2">${esc(n)}</div>`).join("")}
 </article>`;}
async function load(){
 try{
  const d=await (await fetch("/api/monitor")).json(), s=d.summary;
  document.getElementById("updated").textContent=new Date(d.generated_at).toLocaleTimeString();
  document.getElementById("kpis").innerHTML=`
   <div class="kpi gold"><div class="label"><span class="chip">${IC.wallet}</span>Sales today</div><div class="value">${fmt(s.sales_today_total)}</div><div class="note">${s.sales_today_count} verified order(s)</div></div>
   <div class="kpi green"><div class="label"><span class="chip">${IC.chat}</span>Active haggles</div><div class="value">${s.active_haggles}</div><div class="note">${s.conversations} conversation(s) total</div></div>
   <div class="kpi"><div class="label"><span class="chip">${IC.clock}</span>Awaiting payment</div><div class="value">${s.awaiting_payment}</div><div class="note">virtual account issued, exact amount only</div></div>
   <div class="kpi red"><div class="label"><span class="chip">${IC.shield}</span>Fake / wrong payments blocked</div><div class="value">${s.flagged_blocked}</div><div class="note">goods NOT released</div></div>
   <div class="kpi green"><div class="label"><span class="chip">${IC.check}</span>Verified &amp; released</div><div class="value">${s.verified_total}</div><div class="note">provider-confirmed, not screenshot</div></div>`;
  const releases=d.haggles.filter(h=>h.payment_status==="verified");
  const holds=d.haggles.filter(h=>h.payment_status==="flagged");
  const items=[...releases.map(h=>`<div class="item"><span>${IC.check} <b>Release goods</b> — ${esc(h.product)} ${fmt(h.agreed_price)} (${buyerName(h.buyer_id)})</span><span class="badge verified">provider verified</span></div>`),
   ...holds.map(h=>`<div class="item hold"><span>${IC.alert} <b>Hold goods</b> — ${esc(h.product||"order")} (${buyerName(h.buyer_id)}): fake/wrong payment blocked</span><span class="badge flagged">do not release</span></div>`)];
  document.getElementById("release").innerHTML=
   `<div class="inbox"><h2>${IC.inbox} Seller decisions (${items.length})</h2>${items.length?items.join(""):'<div class="clear">✓ All clear — no release or hold decisions waiting.</div>'}</div>`;
  document.getElementById("haggles").innerHTML=d.haggles.length?d.haggles.map(haggleCard).join(""):'<div class="empty">No haggles yet — click “Load demo data” or use the chat simulator.</div>';
  document.getElementById("payments").innerHTML=d.payments.length?d.payments.map(paymentCard).join(""):'<div class="empty">No payments yet.</div>';
  document.getElementById("events").innerHTML=d.events.length?d.events.map(e=>
   `<div class="event ${esc(e.level)}"><time>${new Date(e.at).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}</time><div><b>${buyerName(e.buyer_id)}</b> ${esc(e.text)}</div></div>`).join(""):'<div class="empty">No events yet.</div>';
 }catch(err){document.getElementById("haggles").textContent="Monitor API unavailable: "+err;}
}
async function seed(){await fetch("/api/monitor/seed",{method:"POST"});load();}
let n=10; load();
setInterval(()=>{n--;if(n<=0){n=10;load();}document.getElementById("count").textContent=n;},1000);
</script></body></html>"""
