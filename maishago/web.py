"""Inline HTML pages: seller log, demo chat, seller monitor.

Template 7 "Bento SaaS": light grey canvas, white bento tiles, green
accent, scannable in five seconds. Kept dependency free (no template
engine, no external assets) so the demo runs offline and fast on cheap
phones. Icons are individual inline SVGs from the Neat Icons free set
(neaticons.com, in app use, set not redistributed). Deal steps, payment
tool call cards and the seller decision inbox adapt AffectUI free MIT
patterns (github.com/flohoeller/affectui) as static CSS and JS.
"""

_BENTO_CSS = """
 *{box-sizing:border-box}
 body{font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;background:#f2f4f7;color:#101828;font-size:14.5px}
 a{color:#00775c;font-weight:600}
 .wrap{max-width:980px;margin:0 auto;padding:.55rem .7rem 1.1rem}
 nav{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;justify-content:space-between;padding:.35rem 0}
 .brand{display:flex;align-items:center;gap:.4rem;font-size:1.05rem;font-weight:900;letter-spacing:-.02em}
 .brand .mark{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:9px;background:#008069;color:#fff}
 .links{display:flex;gap:.3rem;flex-wrap:wrap}
 .links a{background:#fff;color:#101828;text-decoration:none;padding:.32rem .65rem;border-radius:999px;box-shadow:0 1px 4px #10182814;font-size:.82rem}
 .links a.on{background:#101828;color:#fff}
 .hero{display:grid;grid-template-columns:1.4fr 1fr;gap:.5rem;margin:.25rem 0 .5rem}
 @media(max-width:820px){.hero{grid-template-columns:1fr}}
 .tile{background:#fff;border-radius:14px;padding:.75rem .85rem;box-shadow:0 1px 4px #10182812}
 .tile h1{margin:.1rem 0 .3rem;font-size:clamp(1.25rem,3vw,1.8rem);letter-spacing:-.03em;line-height:1.05}
 .tile p{margin:.2rem 0;color:#475467;line-height:1.4;font-size:.9rem}
 .eyebrow{display:inline-block;background:#e6f4ef;color:#00775c;font-weight:800;font-size:.66rem;letter-spacing:.06em;text-transform:uppercase;padding:.18rem .45rem;border-radius:999px}
 .bento{display:grid;grid-template-columns:1fr 1fr;gap:.5rem}
 .bento .tile{padding:.55rem .65rem}
 .num{font-size:1.2rem;font-weight:900;letter-spacing:-.03em}
 .num.green{color:#008069}
 .cap{color:#475467;font-size:.79rem;margin-top:.1rem;line-height:1.3}
 .ic{width:15px;height:15px;flex:none;vertical-align:-3px}
 button{background:#008069;color:#fff;border:0;border-radius:999px;padding:.42rem .8rem;font-weight:800;cursor:pointer;font-size:.85rem}
 button:hover{background:#00775c}
 button:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #25d366;outline-offset:2px}
 .badge{display:inline-block;border-radius:999px;padding:.1rem .45rem;font-size:.68rem;font-weight:800;background:#e6f4ef;color:#00775c}
 .badge.lang{background:#e8eefc;color:#274690}
 .badge.flagged,.badge.flag{background:#fde8e8;color:#b42318}
 .badge.verified,.badge.ok{background:#d9f2e3;color:#067647}
 .badge.va_issued{background:#fef0c7;color:#93370d}
 .badge.negotiating{background:#ece9fb;color:#42307d}
 footer{color:#667085;text-align:center;padding:.7rem;font-size:.78rem}
 @media(max-width:640px){.wrap{padding:.45rem .5rem .9rem}.hero{gap:.4rem}.bento{gap:.4rem}.tile{padding:.6rem .7rem}.tile h1{font-size:1.3rem}.links a{padding:.28rem .55rem;font-size:.78rem}}
 @media(prefers-reduced-motion:reduce){*{animation-duration:1ms!important;animation-iteration-count:1!important;transition:none!important}}
"""

_BAG = ('<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M5.43 8.73C5.48 7.87 5.87 7.5 6.73 7.5'
        'h10.54c.86 0 1.25.37 1.3 1.23l.46 8.17c.15 2.7-.94 3.85-3.63 '
        '3.85H8.6c-2.69 0-3.78-1.15-3.63-3.85l.46-8.17Z"/>'
        '<path d="M8.75 7.5V6.25a3.25 3.25 0 0 1 6.5 0V7.5"/></svg>')


def _nav(active: str) -> str:
    def cls(name):
        return ' class="on"' if name == active else ""
    return (
        '<nav><div class="brand"><span class="mark">' + _BAG + '</span>'
        ' MaiShago</div><div class="links">'
        f'<a href="/demo"{cls("demo")}>Demo</a>'
        f'<a href="/chat"{cls("chat")}>Chat</a>'
        f'<a href="/seller"{cls("seller")}>Products</a>'
        f'<a href="/monitor"{cls("monitor")}>Seller monitor</a>'
        f'<a href="/"{cls("log")}>Seller log</a>'
        '</div></nav>')


def _hero(title: str, sub: str) -> str:
    return (
        '<div class="hero"><div class="tile">'
        '<span class="eyebrow">For Nigerian WhatsApp sellers</span>'
        f'<h1>{title}</h1><p>{sub}</p></div>'
        '<div class="bento">'
        '<div class="tile"><div class="num">5</div>'
        '<div class="cap">languages: English, Pidgin, Hausa, Yoruba, Igbo</div></div>'
        '<div class="tile"><div class="num green">Floor held</div>'
        '<div class="cap">Your lowest price is enforced in code, never crossed</div></div>'
        '<div class="tile"><div class="cap"><b>Payment verified</b> before goods '
        'release. Screenshots never count.</div></div>'
        '<div class="tile"><div class="num">24/7</div>'
        '<div class="cap">selling while you sleep</div></div>'
        '</div></div>')


SELLER_LOG_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago Seller Log</title>
<style>""" + _BENTO_CSS + """
 .card{background:#fff;border-radius:14px;padding:.75rem .85rem;margin:.5rem 0;box-shadow:0 1px 4px #10182812}
 h2{margin:.05rem 0 .5rem;font-size:.98rem;letter-spacing:-.01em}
 details.conv{background:#fff;border-radius:14px;margin:.45rem 0;box-shadow:0 1px 4px #10182812;overflow:hidden}
 details.conv summary{cursor:pointer;list-style:none;padding:.6rem .8rem;display:flex;flex-wrap:wrap;gap:.3rem .55rem;align-items:center}
 details.conv summary::-webkit-details-marker{display:none}
 details.conv summary .chev{margin-left:auto;color:#667085;font-weight:800;transition:transform .2s}
 details.conv[open ] summary .chev{transform:rotate(180deg)}
 details.conv .who{font-weight:900;font-size:.92rem}
 details.conv .meta{color:#475467;font-size:.82rem}
 details.conv .body{padding:0 .8rem .7rem;border-top:1px solid #eaecf0}
 .msg{margin:.3rem 0;display:flex}.buyer{justify-content:flex-end}
 .bubble{display:inline-block;padding:.42rem .65rem;border-radius:12px;max-width:86%;white-space:pre-wrap;line-height:1.38;font-size:.9rem}
 .buyer .bubble{background:#d9f2e3}.maishago .bubble{background:#f2f4f7}
 .note{display:inline-block;background:#fef0c7;color:#93370d;border-radius:9px;padding:.3rem .55rem;margin:.2rem 0;font-size:.85rem;font-weight:700}
 table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #eaecf0;padding:.35rem .3rem;font-size:.86rem;text-align:left}
 .empty{color:#475467;padding:.4rem 0;font-size:.88rem}
</style></head><body><div class="wrap">
""" + _nav("log") + _hero(
    "Seller Log",
    "Every conversation, agreed price and payment verdict in one place. "
    "Tap a conversation to drop it down and read the full chat.") + """
<div id="orders"></div>
<div class="card"><h2>Conversations</h2><div id="convs">Loading...</div></div>
<footer>MaiShago seller log. Payment must verify before goods release.</footer>
</div>
<script>
const fmt=n=>n==null?"Not yet":"\\u20a6"+Number(n).toLocaleString();
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const openIds=new Set();
async function load(){
 const d=await (await fetch("/api/conversations")).json();
 document.getElementById("orders").innerHTML = d.orders.length ?
  `<div class="card"><h2>Payment checks</h2><table><tr><th>Buyer</th><th>Product</th><th>Agreed</th><th>Verdict</th><th>Alert ref</th></tr>`+
  d.orders.map(o=>`<tr><td>${esc(o.buyer_id)}</td><td>${esc(o.product)}</td><td>${fmt(o.agreed_price)}</td>
   <td><span class="badge ${o.verdict==="VERIFIED"?"ok":"flag"}">${esc(o.verdict)}</span></td><td>${esc(o.alert_reference||"Not yet")}</td></tr>`).join("")+
  `</table></div>` : "";
 document.getElementById("convs").innerHTML = d.conversations.length ?
  d.conversations.map(c=>`<details class="conv" data-id="${esc(c.buyer_id)}" ${openIds.has(c.buyer_id)?"open":""}>
   <summary><span class="who">${esc(c.buyer_id)}</span>
   <span class="badge">${esc(c.state)}</span>
   <span class="meta">${esc(c.product||"No product yet")} · agreed <b>${fmt(c.agreed_price)}</b> · ${c.history.length} messages</span>
   <span class="chev" aria-hidden="true">&#9662;</span></summary>
   <div class="body">
   <p class="meta">Product: <b>${esc(c.product||"Not yet")}</b> · Current price: ${fmt(c.current_offer)}
   · Agreed: <b>${fmt(c.agreed_price)}</b> · Ref: ${esc(c.reference||"Not yet")} · Language: ${esc(c.language||"english")}</p>
   ${c.seller_notifications.map(n=>`<p><span class="note">${esc(n)}</span></p>`).join("")}
   ${c.history.map(m=>`<div class="msg ${esc(m.role)}"><span class="bubble">${esc(m.text)}</span></div>`).join("")}
   </div></details>`).join("")
  : "<div class='empty'>No conversations yet. Try the <a href='/demo'>demo chat</a>.</div>";
 document.querySelectorAll("details.conv").forEach(el=>{
  el.addEventListener("toggle",()=>{
   if(el.open)openIds.add(el.dataset.id);else openIds.delete(el.dataset.id);});});
}
load(); setInterval(load, 10000);
</script></body></html>"""

LANDING_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago Demo</title>
<style>""" + _BENTO_CSS + """
 .steps{display:grid;grid-template-columns:repeat(3,1fr);gap:.5rem;margin-bottom:.5rem}
 @media(max-width:700px){.steps{grid-template-columns:1fr}}
 .steps .tile h2{margin:.05rem 0 .2rem;font-size:.92rem}
 .steps .tile p{margin:0}
 .openchat{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;justify-content:space-between}
 .openchat h2{margin:.05rem 0 .2rem;font-size:1rem}
 .bigbtn{display:inline-block;background:#008069;color:#fff;text-decoration:none;border-radius:999px;padding:.6rem 1.1rem;font-weight:900;font-size:.95rem}
 .bigbtn:hover{background:#00775c}
 .prods{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:.5rem}
 .prod{background:#fff;border-radius:14px;padding:.7rem .8rem;box-shadow:0 1px 4px #10182812}
 .prod b{font-size:.95rem}.prod .price{font-size:1.15rem;font-weight:900;margin:.25rem 0}
 .prod .row{display:flex;justify-content:space-between;align-items:center;gap:.4rem;margin-top:.45rem}
 .prod a{font-size:.82rem}
 .badge.out{background:#fde8e8;color:#b42318}.badge.low{background:#fef0c7;color:#93370d}
 h2.sec{margin:.6rem 0 .45rem;font-size:1rem}
</style></head><body><div class="wrap">
""" + _nav("demo") + _hero(
    "Haggles like you. Never below your floor.",
    "Buyers chat in Pidgin, Hausa, Yoruba, Igbo or English. MaiShago "
    "negotiates within your floor and verifies payment before goods "
    "release.") + """
<div class="tile openchat" style="margin-bottom:.5rem">
 <div><h2>Try the live haggle</h2>
 <p>The chat opens on its own page, like a buyer messaging your shop.</p></div>
 <a class="bigbtn" href="/chat">Open chat</a>
</div>
<div class="steps">
 <div class="tile"><h2>1. Buyer haggles</h2><p>English by default. Pidgin, Hausa, Yoruba and Igbo when the buyer writes that way.</p></div>
 <div class="tile"><h2>2. Floor held in code</h2><p>Concessions shrink each round and stop at your floor. On agreement the buyer gets a one time virtual account for the agreed amount.</p></div>
 <div class="tile"><h2>3. Verified, then release</h2><p>Underpayment or a fake alert gets flagged and goods stay put. Overpayment verifies and the excess is flagged for refund. Stock drops only after verified payment.</p></div>
</div>
<h2 class="sec">In the shop now</h2>
<div class="prods" id="prods">Loading products...</div>
<footer>Built with FastAPI · Gemini phrasing · WhatsApp ready · mock virtual account, no real money moves. Seller? <a href="/seller">Add products and stock</a>.</footer>
</div>
<script>
const fmt=n=>"\\u20a6"+Number(n).toLocaleString();
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function load(){
 const ps=await (await fetch("/api/products")).json();
 document.getElementById("prods").innerHTML=ps.length?ps.map(p=>`
  <div class="prod"><b>${esc(p.name)}</b>
  <div class="price">${fmt(p.asking_price)}</div>
  <span class="badge ${p.stock===0?"out":p.stock<=2?"low":""}">${p.stock===0?"Out of stock":p.stock+" in stock"}</span>
  <div class="row">${p.stock>0?`<a href="/chat?product=${encodeURIComponent(p.name)}">Haggle in chat</a>`:"<span></span>"}</div>
  </div>`).join(""):"<div class='prod'>No products yet. The seller can add some.</div>";
}
load();
</script></body></html>"""

DEMO_CHAT_HTML = LANDING_HTML

CHAT_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago Chat</title>
<style>""" + _BENTO_CSS + """
 .wrap{max-width:600px}
 #phone{background:#fff;border-radius:18px;box-shadow:0 6px 24px #1018281f;overflow:hidden;display:flex;flex-direction:column;height:min(760px,calc(100dvh - 92px))}
 #phone header{background:#008069;color:#fff;padding:.6rem .8rem}
 #phone header b{font-size:.98rem} #phone header small{display:block;opacity:.9;margin-top:.1rem;line-height:1.35;font-size:.8rem}
 #phone header a{color:#c8f7d4}
 #chat{flex:1;overflow-y:auto;padding:.65rem;display:flex;flex-direction:column;gap:.35rem;background:#f7f8f7}
 .bubble{max-width:86%;padding:.45rem .65rem;border-radius:12px;white-space:pre-wrap;line-height:1.38;font-size:.9rem;box-shadow:0 1px 2px #10182814}
 .buyer{align-self:flex-end;background:#d9f2e3}.maishago{align-self:flex-start;background:#fff}
 .note{align-self:center;background:#fef0c7;font-size:.86em;text-align:center}
 .options{align-self:flex-start;display:flex;gap:.35rem;flex-wrap:wrap;max-width:92%;padding:.1rem 0 .25rem}
 .options button{padding:.34rem .62rem;font-size:.79rem;background:#e6f4ef;color:#00775c;border:1px solid #bfe3d4}
 .options button:hover{background:#d3ecdf}
 .options button.dark{background:#101828;color:#fff;border-color:#101828}
 .options button:disabled{background:#eaecf0;color:#98a2b3;border-color:#eaecf0;cursor:not-allowed}
 #bar{display:flex;gap:.4rem;padding:.45rem;background:#fff;border-top:1px solid #eaecf0}
 #msg{flex:1;border:1px solid #d0d5dd;border-radius:999px;padding:.5rem .8rem;font-size:.92rem;min-width:0}
 #send{width:38px;height:38px;padding:0;display:inline-flex;align-items:center;justify-content:center;flex:none}
</style></head><body><div class="wrap">
""" + _nav("chat") + """
<div id="phone">
 <header><b>""" + _BAG + """ MaiShago</b><small>online, haggles for you, holds your floor, verifies payment before release · <a href="/monitor">seller monitor</a></small></header>
 <div id="chat"></div>
 <div id="bar"><input id="msg" placeholder="Type a message..." autocomplete="off">
 <button id="send" onclick="send()" aria-label="Send message"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19.54 6.5c1.02-2.45.41-3.06-2.04-2.04L7.41 8.66C4.32 9.95 4.33 11.03 7.43 12.27l2.6 1.04c.36.14.56.34.7.7l1.04 2.6c1.24 3.1 2.32 3.11 3.61.02l3.16-10.13Z"/><path d="M11.25 12.75 15.5 8.5"/></svg></button></div>
</div>
<footer>This chat page is the buyer view. Prices, floor and stock come from the seller catalogue.</footer>
</div>
<script>
let buyerId = "demo-" + Math.random().toString(36).slice(2,9);
let lastAgreed = null;
const chat = document.getElementById("chat"), input = document.getElementById("msg");
const fmt=n=>"\\u20a6"+Number(n).toLocaleString();
function add(text, cls){const d=document.createElement("div");d.className="bubble "+cls;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;}
function stamp(){const d=new Date(),p=n=>String(n).padStart(2,"0");
 return `${p(d.getDate())}/${p(d.getMonth()+1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;}
function clearOptions(){chat.querySelectorAll(".options").forEach(e=>e.remove());}
// Options live inside the chat, under the latest MaiShago message, and
// only appear when they fit the moment: products after the welcome,
// haggle offers after a price quote, payment options after agreement.
// Picking one, or typing your own message, clears them.
function showOptions(items){
 clearOptions();
 if(!items.length) return;
 const box=document.createElement("div");box.className="options";
 items.forEach(it=>{
  const b=document.createElement("button");
  b.textContent=it.label;
  if(it.dark) b.className="dark";
  b.disabled=!!it.disabled;
  b.onclick=()=>{clearOptions();it.action();};
  box.appendChild(b);});
 chat.appendChild(box);chat.scrollTop=chat.scrollHeight;
}
async function productOptions(){
 const ps=await (await fetch("/api/products")).json();
 showOptions(ps.map(p=>({
  label:p.stock>0?`${p.name} · ${fmt(p.asking_price)} · ${p.stock} in stock`:`${p.name} · out of stock`,
  dark:true, disabled:p.stock<=0,
  action:()=>post(`How much is the ${p.name}?`)})));
}
function haggleOptions(price){
 const round500=n=>Math.max(500,Math.round(n/500)*500);
 const offers=[...new Set([0.7,0.8,0.9].map(f=>round500(price*f)))]
  .filter(n=>n<price);
 showOptions([
  ...offers.map(n=>({label:`I can pay ${fmt(n)}`,
   action:()=>post(`I can pay ${fmt(n)}`)})),
  {label:`Okay, ${fmt(price)}. I will pay now`,
   action:()=>post(`Okay, ${fmt(price)}. I will pay now`)}]);
}
function paymentOptions(){
 showOptions([
  {label:`Pay ${fmt(lastAgreed)} to virtual account`,action:()=>payVA()},
  {label:"Pay \\u20a69,500 to virtual account",action:()=>payVA(9500)},
  {label:"Overpay agreed amount",action:payOver},
  {label:"Send fake alert",action:sendFake},
  {label:"Send correct alert",action:sendReal},
  {label:"Reset chat",action:resetChat}]);
}
function doneOptions(){
 showOptions([
  {label:"Buy something else",dark:true,action:()=>{
    add("What else would you like? Pick one, or type it.","maishago");
    productOptions();}},
  {label:"Reset chat",action:resetChat}]);
}
function show(d){
 add(d.reply,"maishago");
 if(d.agreed_price) lastAgreed=d.agreed_price;
 if(d.seller_notification) add("Seller notification: "+d.seller_notification,"note");
 // Contextual next steps, matched to where the deal actually is.
 if(d.verdict==="VERIFIED"||d.state==="done"||d.state==="verified") doneOptions();
 else if(d.state==="awaiting_payment"||d.state==="agreed"||d.state==="flagged") paymentOptions();
 else if((d.state==="quote"||d.state==="haggling")&&d.price) haggleOptions(d.price);
 else productOptions();
}
async function post(message){
 clearOptions();
 add(message,"buyer");
 const r = await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({buyer_id:buyerId,message,expected_sender:"Chinedu Okafor"})});
 show(await r.json());
}
function send(){const v=input.value.trim();if(!v)return;input.value="";post(v);}
async function payVA(amount){
 clearOptions();
 add(amount ? `Transferring ${fmt(amount)} to the virtual account...`
            : "Transferring the agreed amount to the virtual account...","buyer");
 const r = await fetch("/api/simulate-payment",{method:"POST",
  headers:{"Content-Type":"application/json"},
  body:JSON.stringify({buyer_id:buyerId,amount:amount||null})});
 show(await r.json());
}
function payOver(){payVA(lastAgreed?lastAgreed+5500:45000);}
function sendFake(){post(`Credit Alert: \\u20a69,500.00 received from EMEKA FRAUD via GTBank on ${stamp()}. Ref: FTFAKE${Date.now()}`);}
function sendReal(){post(`Credit Alert: ${fmt(lastAgreed||39500)}.00 received from CHINEDU OKAFOR via GTBank on ${stamp()}. Ref: FT${Date.now()}`);}
function resetChat(){buyerId="demo-"+Math.random().toString(36).slice(2,9);lastAgreed=null;chat.innerHTML="";greet();}
function greet(){
 add("Welcome! This is MaiShago. Pick a product, ask me for a price, or type your own haggle. I reply in English unless you write in Pidgin, Hausa, Yoruba or Igbo. No screenshot releases goods, payment must verify first.","maishago");
 productOptions();
}
input.addEventListener("keydown",e=>{if(e.key==="Enter")send();});
const wanted=new URLSearchParams(location.search).get("product");
if(wanted){add("Welcome! This is MaiShago.","maishago");post(`How much is the ${wanted}?`);}
else greet();
</script></body></html>"""

SELLER_PRODUCTS_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago Seller Products</title>
<style>""" + _BENTO_CSS + """
 .card{background:#fff;border-radius:14px;padding:.75rem .85rem;margin:.5rem 0;box-shadow:0 1px 4px #10182812}
 h2{margin:.05rem 0 .5rem;font-size:.98rem}
 .form{display:grid;grid-template-columns:2fr 1fr 1fr 1fr;gap:.45rem}
 @media(max-width:760px){.form{grid-template-columns:1fr 1fr}}
 label{font-size:.75rem;font-weight:800;color:#475467;display:grid;gap:.25rem}
 input{border:1px solid #d0d5dd;border-radius:10px;padding:.5rem .6rem;font-size:.92rem;width:100%;min-width:0}
 .hint{color:#667085;font-size:.8rem;margin:.45rem 0 0;line-height:1.4}
 .msg{margin:.5rem 0;font-weight:800;font-size:.88rem}
 .msg.err{color:#b42318}.msg.ok{color:#067647}
 .prod{border:1px solid #eaecf0;border-radius:12px;padding:.65rem;margin:.45rem 0;background:#f9fafb}
 .prod .head{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;justify-content:space-between;margin-bottom:.5rem}
 .prod .head b{font-size:.95rem}
 .edit{display:grid;grid-template-columns:1fr 1fr 1fr auto auto;gap:.4rem;align-items:end}
 @media(max-width:760px){.edit{grid-template-columns:1fr 1fr}}
 button.danger{background:#fde8e8;color:#b42318}
 button.ghost{background:#e6f4ef;color:#00775c}
 .badge.out{background:#fde8e8;color:#b42318}.badge.low{background:#fef0c7;color:#93370d}
</style></head><body><div class="wrap">
""" + _nav("seller") + _hero(
    "Your products, your floor, your stock.",
    "Add what you sell with your asking price, your secret floor and how "
    "many you have. MaiShago haggles from this list and stock drops only "
    "after a verified payment.") + """
<div class="card"><h2>Add a product</h2>
 <div class="form">
  <label>Product name<input id="p-name" placeholder="e.g. leather sandals"></label>
  <label>Asking price ₦<input id="p-asking" type="number" min="1" placeholder="15000"></label>
  <label>Floor price ₦ (secret)<input id="p-floor" type="number" min="1" placeholder="11000"></label>
  <label>Stock count<input id="p-stock" type="number" min="0" placeholder="10"></label>
  <label>Other names buyers use (optional)<input id="p-aliases" placeholder="sandals, slippers"></label>
 </div>
 <p class="hint">The floor is the lowest MaiShago will ever accept, enforced in code. Buyers never see it.</p>
 <div class="msg" id="add-msg"></div>
 <button onclick="addProduct()">Add product</button>
</div>
<div class="card"><h2>Products in the shop</h2><div id="list">Loading...</div></div>
<footer>Changes apply to the chat straight away. <a href="/chat">Open chat</a> to test a haggle.</footer>
</div>
<script>
const fmt=n=>"\\u20a6"+Number(n).toLocaleString();
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const val=id=>document.getElementById(id).value.trim();
function note(id,text,ok){const e=document.getElementById(id);e.textContent=text;e.className="msg "+(ok?"ok":"err");}
async function addProduct(){
 const body={name:val("p-name"),asking_price:Number(val("p-asking")),
  floor_price:Number(val("p-floor")),stock:Number(val("p-stock")),
  aliases:val("p-aliases")?val("p-aliases").split(",").map(s=>s.trim()).filter(Boolean):[]};
 const r=await fetch("/api/products",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const d=await r.json();
 if(!r.ok){note("add-msg",d.detail||"Could not add that product.",false);return;}
 note("add-msg",`Added ${d.name} at ${fmt(d.asking_price)} with ${d.stock} in stock.`,true);
 ["p-name","p-asking","p-floor","p-stock","p-aliases"].forEach(id=>document.getElementById(id).value="");
 load();
}
async function saveProduct(name,btn){
 const card=btn.closest(".prod");
 const body={asking_price:Number(card.querySelector(".e-asking").value),
  floor_price:Number(card.querySelector(".e-floor").value),
  stock:Number(card.querySelector(".e-stock").value)};
 const r=await fetch("/api/products/"+encodeURIComponent(name),
  {method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const d=await r.json();
 if(!r.ok){note("add-msg",d.detail||"Could not save.",false);return;}
 note("add-msg",`Saved ${d.name}: ${fmt(d.asking_price)}, floor ${fmt(d.floor_price)}, ${d.stock} in stock.`,true);
 load();
}
async function deleteProduct(name){
 if(!confirm(`Remove ${name} from the shop?`))return;
 const r=await fetch("/api/products/"+encodeURIComponent(name),{method:"DELETE"});
 if(!r.ok){note("add-msg","Could not remove that product.",false);return;}
 note("add-msg",`Removed ${name}.`,true);load();
}
async function load(){
 const ps=await (await fetch("/api/products")).json();
 document.getElementById("list").innerHTML=ps.length?ps.map(p=>`
  <div class="prod"><div class="head"><b>${esc(p.name)}</b>
  <span class="badge ${p.stock===0?"out":p.stock<=2?"low":""}">${p.stock===0?"Out of stock":p.stock+" in stock"}</span></div>
  <div class="edit">
   <label>Asking ₦<input class="e-asking" type="number" min="1" value="${p.asking_price}"></label>
   <label>Floor ₦<input class="e-floor" type="number" min="1" value="${p.floor_price}"></label>
   <label>Stock<input class="e-stock" type="number" min="0" value="${p.stock}"></label>
   <button class="ghost" onclick="saveProduct('${esc(p.name).replace(/'/g,"\\\\'")}',this)">Save</button>
   <button class="danger" onclick="deleteProduct('${esc(p.name).replace(/'/g,"\\\\'")}')">Delete</button>
  </div></div>`).join(""):"No products yet. Add your first one above.";
}
load();
</script></body></html>"""



MONITOR_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MaiShago Seller Monitor</title>
<style>""" + _BENTO_CSS + """
 .toolbar{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;justify-content:space-between;margin:.15rem 0 .5rem}
 .live{display:inline-flex;align-items:center;gap:.35rem;background:#fff;border-radius:999px;padding:.35rem .65rem;font-weight:800;font-size:.82rem;box-shadow:0 1px 4px #10182814}
 .dot{width:8px;height:8px;border-radius:50%;background:#12b76a;animation:pulse 1.4s infinite}
 @keyframes pulse{0%{box-shadow:0 0 0 0 #12b76a55}70%{box-shadow:0 0 0 9px transparent}100%{box-shadow:0 0 0 0 transparent}}
 .cta-note{font-size:.72rem;color:#667085;text-align:right;margin-top:.25rem}
 .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(138px,1fr));gap:.5rem;margin-bottom:.5rem}
 .kpi{background:#fff;border-radius:14px;padding:.65rem .75rem;box-shadow:0 1px 4px #10182812}
 .kpi .label{display:flex;align-items:center;gap:.35rem;font-size:.66rem;text-transform:uppercase;letter-spacing:.07em;color:#667085;font-weight:800}
 .kpi .value{font-size:1.3rem;font-weight:900;letter-spacing:-.03em;margin:.2rem 0 .08rem}
 .kpi .note{color:#475467;font-size:.78rem;line-height:1.3}
 .kpi.gold .value{color:#b54708}.kpi.red .value{color:#b42318}.kpi.green .value{color:#067647}
 .chip{display:inline-flex;align-items:center;justify-content:center;width:23px;height:23px;border-radius:7px;background:#e6f4ef;color:#008069}
 .kpi.gold .chip{background:#fef0c7;color:#b54708}.kpi.red .chip{background:#fde8e8;color:#b42318}
 .grid{display:grid;grid-template-columns:1.65fr 1fr;gap:.5rem;align-items:start}
 @media(max-width:900px){.grid{grid-template-columns:1fr}}
 section{background:#fff;border-radius:14px;padding:.75rem .85rem;margin-bottom:.5rem;box-shadow:0 1px 4px #10182812}
 h2{margin:.05rem 0 .5rem;font-size:.98rem;letter-spacing:-.01em;display:flex;align-items:center;gap:.4rem}
 h2 .ic{color:#008069}
 .card{background:#f9fafb;border:1px solid #eaecf0;border-radius:12px;padding:.65rem;margin:.45rem 0;font-size:.9rem;animation:fadein .4s ease both}
 @keyframes fadein{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
 .row{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;justify-content:space-between}
 .prices{display:grid;grid-template-columns:repeat(auto-fit,minmax(86px,1fr));gap:.35rem;margin:.5rem 0}
 .price{background:#fff;border:1px solid #eaecf0;border-radius:10px;padding:.38rem}
 .price small{display:block;color:#667085;text-transform:uppercase;font-size:.6rem;letter-spacing:.05em;font-weight:700}
 .price b{font-size:.92rem}.floor b{color:#b42318}.agreed b{color:#067647}
 .bar{height:6px;background:#eaecf0;border-radius:99px;overflow:hidden}
 .bar i{display:block;height:100%;background:linear-gradient(90deg,#f79009,#12b76a);border-radius:99px;transition:width .6s}
 .barlabels{display:flex;justify-content:space-between;gap:.4rem;flex-wrap:wrap;font-size:.7rem;color:#667085;margin-top:.2rem}
 .va{font-family:ui-monospace,monospace;background:#101828;color:#a6f4c5;border-radius:0 0 10px 10px;padding:.45rem .6rem;word-break:break-all;line-height:1.4;font-size:.82rem}
 .event{display:flex;gap:.5rem;padding:.4rem .05rem;border-bottom:1px solid #eaecf0;font-size:.85rem;line-height:1.35}
 .event time{color:#667085;white-space:nowrap;font-size:.74rem;padding-top:.1rem}
 .event.alert{color:#b42318}.event.ok{color:#067647}
 .empty{color:#475467;padding:.45rem 0;font-size:.88rem}
 .release{background:#067647;color:#fff;border-radius:10px;padding:.5rem .7rem;margin:.4rem 0;font-size:.88rem;font-weight:700}
 .steps{display:flex;gap:.25rem;flex-wrap:wrap;margin:.45rem 0 .3rem;padding:0;list-style:none}
 .steps li{display:flex;align-items:center;gap:.25rem;font-size:.7rem;font-weight:700;color:#667085;background:#eaecf0;border-radius:999px;padding:.2rem .45rem}
 .steps li.done{color:#067647;background:#d9f2e3}
 .steps li.now{color:#93370d;background:#fef0c7;box-shadow:inset 0 0 0 1px #fdb022}
 .steps .tick{width:15px;height:15px;border-radius:50%;background:#12b76a;display:inline-flex;align-items:center;justify-content:center}
 .steps .tick svg{width:9px;height:9px}.steps .tick path{stroke:#fff;stroke-width:2;fill:none}
 .toolcall{border:1px solid #d0d5dd;border-radius:10px;overflow:hidden;margin-top:.45rem;background:#fff}
 .toolcall .head{display:flex;gap:.45rem;align-items:center;padding:.45rem .6rem;font-size:.88rem;background:#f2f4f7;font-weight:800;flex-wrap:wrap}
 .toolcall[data-status="flagged"] .head{background:#fde8e8;color:#b42318}
 .toolcall[data-status="verified"] .head{background:#d9f2e3;color:#067647}
 .toolcall .glyph{width:18px;height:18px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;background:#008069;color:#fff;flex:none}
 .toolcall[data-status="flagged"] .glyph{background:#b42318}
 .toolcall .meta{margin-left:auto;font-size:.8rem;opacity:.75}
 .inbox{background:#fff;border-radius:14px;padding:.75rem .85rem;margin-bottom:.5rem;box-shadow:0 1px 4px #10182812}
 .inbox h2{margin-bottom:.4rem}
 .inbox .item{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;justify-content:space-between;background:#f0fdf4;border:1px solid #abefc6;border-radius:11px;padding:.5rem .7rem;margin:.35rem 0;font-size:.88rem}
 .inbox .item.hold{background:#fef3f2;border-color:#fecdca;color:#7a271a}
 .inbox .clear{color:#475467;padding:.35rem 0}
</style></head><body><div class="wrap">
""" + _nav("monitor") + _hero(
    "Seller stays in control.",
    "Live haggles, floor protected in code, fake alerts blocked. "
    "You only release goods when payment verifies.") + """
<div class="toolbar">
 <span class="live"><span class="dot"></span> MaiShago working · LIVE · refresh <span id="count">10</span>s</span>
 <span><button onclick="seed()">Load demo data, see a verified sale</button>
 <div class="cta-note">Seeded demo only, no real money moves</div></span>
</div>
<div class="kpis" id="kpis"><div class="kpi"><div class="label">Loading</div><div class="value">...</div></div></div>
<div id="release"></div>
<div class="grid">
 <div>
  <section><h2>Active and recent haggles</h2><div id="haggles" class="empty">Loading...</div></section>
  <section><h2>Payments, virtual accounts and verdicts</h2><div id="payments" class="empty">Loading...</div></section>
 </div>
 <section><h2>Stock</h2><div id="stock" class="empty">Loading...</div></section>
 <section><h2>Recent events and alerts</h2><div id="events" class="empty">Loading...</div></section>
</div>
<footer>Demo surface with a mock virtual account provider. No real bank or external API. Updated <span id="updated">just now</span></footer>
</div>
<script>
const fmt=n=>n==null?"Not yet":"\\u20a6"+Number(n).toLocaleString();
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const langName={pidgin:"Pidgin",hausa:"Hausa",yoruba:"Yoruba",igbo:"Igbo",english:"English"};
const svg=p=>'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+p+'</svg>';
const IC={
 wallet:svg('<path d="M2.75 6.45C2.75 5.08 3.33 4.5 4.7 4.5h10.1c1.36 0 1.95.58 1.95 1.95V7.75h2.55c1.36 0 1.95.59 1.95 1.95v6.37c0 2.22-.96 3.18-3.18 3.18H5.93c-2.22 0-3.18-.96-3.18-3.18V6.45Z"/><path d="M2.75 7.75h14M21.25 11.5H18c-.77 0-1.25.53-1.25 1.75s.48 1.75 1.25 1.75h3.25"/>'),
 chat:svg('<path d="M3 8.55C3 5.37 4.37 4 7.55 4h8.9C19.64 4 21 5.37 21 8.55v4.9c0 3.19-1.36 4.55-4.55 4.55H9.46c-.32 0-.58.06-.87.21L4.88 20.06C3.56 20.72 3 20.37 3 18.9V8.55Z"/><path d="M7.5 9h9M7.5 13H13"/>'),
 clock:svg('<circle cx="12" cy="12" r="9.25"/><path d="M12 7v5l3.5 2"/>'),
 shield:svg('<path d="M4.75 11.5V7.29c0-1.25.5-1.98 1.68-2.43l4.65-1.76c.64-.25 1.2-.25 1.84 0l4.65 1.76c1.18.45 1.68 1.18 1.68 2.43V11.5c0 4.75-3.5 8.25-7.25 9.75C8.25 19.75 4.75 16.25 4.75 11.5Z"/>'),
 check:svg('<circle cx="12" cy="12" r="9.25"/><path d="M7.75 11.75l2.17 2.17c.58.58 1.08.58 1.66 0l4.67-4.67"/>'),
 inbox:svg('<path d="M3 8.05C3 4.87 4.37 3.5 7.55 3.5h8.9C19.64 3.5 21 4.87 21 8.05v7.9c0 3.18-1.36 4.55-4.55 4.55h-8.9C4.37 20.5 3 19.13 3 15.95V8.05Z"/><path d="M3 13.5h3.76c.52 0 .85.19 1.12.63l.74 1.24c.27.44.6.63 1.12.63h4.52c.52 0 .85-.19 1.12-.63l.74-1.24c.27-.44.6-.63 1.12-.63H21"/>'),
 alert:svg('<path d="M9.75 6.91c1.57-2.74 2.93-2.74 4.5 0l5.01 8.69c1.57 2.73.89 3.9-2.26 3.9H7c-3.15 0-3.83-1.17-2.26-3.9l5.01-8.69Z"/><path d="M12 9v4"/><circle cx="12" cy="16.25" r="1" fill="currentColor"/>'),
 user:svg('<circle cx="12" cy="8" r="3.75"/><path d="M4.5 20c1.2-3.2 4-4.75 7.5-4.75S18.3 16.8 19.5 20"/>'),
 bag:svg('<path d="M5.43 8.73C5.48 7.87 5.87 7.5 6.73 7.5h10.54c.86 0 1.25.37 1.3 1.23l.46 8.17c.15 2.7-.94 3.85-3.63 3.85H8.6c-2.69 0-3.78-1.15-3.63-3.85l.46-8.17Z"/><path d="M8.75 7.5V6.25a3.25 3.25 0 0 1 6.5 0V7.5"/>'),
 lock:svg('<path d="M4 14.55C4 11.37 5.37 10 8.55 10h6.9C18.64 10 20 11.37 20 14.55v1.9c0 3.19-1.36 4.55-4.55 4.55h-6.9C5.37 21 4 19.64 4 16.45v-1.9Z"/><path d="M8.5 10V6.5a3.5 3.5 0 0 1 7 0V10M12 14.5v2"/>')};
const buyerName=id=>esc(String(id).replace(/^demo-monitor-/,"").replace(/^demo-/,"demo · "));
function dealSteps(h){
 const steps=[["Asking",!!h.asking_price],["Haggling",h.rounds>0||!!h.last_buyer_offer],
  ["Agreed",!!h.agreed_price],["Account issued",!!h.virtual_account],
  ["Verified",h.payment_status==="verified"]];
 let now=steps.findIndex(x=>!x[1]); if(now<0)now=steps.length;
 return `<ol class="steps" aria-label="Deal progress">`+steps.map((x,i)=>
  `<li class="${x[1]?"done":i===now?"now":""}">${x[1]?'<span class="tick"><svg viewBox="0 0 12 12"><path d="M2 6.5 4.8 9 10 3"/></svg></span>':""}${x[0]}</li>`).join("")+"</ol>";
}
function haggleCard(h){
 const pct=(h.asking_price&&h.current_offer)?Math.max(4,Math.min(100,100*(h.asking_price-h.current_offer)/Math.max(1,h.asking_price-h.floor_price))):4;
 return `<article class="card"><div class="row"><b>${IC.user} ${buyerName(h.buyer_id)}</b>
  <span><span class="badge lang">${esc(langName[h.language]||h.language)}</span>
  <span class="badge ${esc(h.payment_status)}">${esc(h.payment_label)}</span></span></div>
  <div style="margin-top:.4rem">${IC.bag} <b>${h.quantity>1?h.quantity+" x ":""}${esc(h.product||"No product yet")}</b> · state: ${esc(h.state)} · rounds: ${h.rounds}${h.reference?" · ref "+esc(h.reference):""}</div>
  <div class="prices">
   <div class="price"><small>Asking</small><b>${fmt(h.asking_price)}</b></div>
   <div class="price"><small>Buyer last offer</small><b>${fmt(h.last_buyer_offer)}</b></div>
   <div class="price"><small>MaiShago current</small><b>${fmt(h.current_offer)}</b></div>
   <div class="price floor"><small>${IC.lock} Seller floor</small><b>${fmt(h.floor_price)}</b></div>
   <div class="price agreed"><small>Agreed</small><b>${fmt(h.agreed_price)}</b></div>
  </div>
  ${dealSteps(h)}
  <div class="bar"><i style="width:${pct}%"></i></div>
  <div class="barlabels"><span>asking ${fmt(h.asking_price)}</span><span>concession progress</span><span>floor ${fmt(h.floor_price)}, never breached</span></div>
 </article>`;}
function paymentCard(h){
 const va=h.virtual_account;
 return `<article class="card"><div class="row"><b>${buyerName(h.buyer_id)} · ${esc(h.product||"order")}</b>
 <span class="badge ${esc(h.payment_status)}">${esc(h.payment_label)}</span></div>
 <div style="margin-top:.45rem">Agreed <b>${fmt(h.agreed_price)}</b>${h.paid_amount?` · paid <b>${fmt(h.paid_amount)}</b>`:""}${h.refund_due?` · <b>refund excess ${fmt(h.refund_due)}</b>`:""} · ref ${esc(h.reference||"Not yet")} · verdict ${esc(h.latest_verdict||"pending")}</div>
 <div class="toolcall" data-status="${esc(h.payment_status)}"><div class="head"><span class="glyph">${h.payment_status==="verified"?"\\u2713":h.payment_status==="flagged"?"!":"\\u25f7"}</span><span>verify_payment · ${esc(h.latest_verdict||"pending")}</span><span class="meta">${esc(h.reference||"")}</span></div>
 ${va?`<div class="va">${IC.wallet} ${esc(va.bank_name)}<br>Account: <b>${esc(va.account_number)}</b> · agreed amount ${fmt(va.amount)}${va.paid_amount?` · paid ${fmt(va.paid_amount)}`:""}${va.excess_amount?` · refund excess ${fmt(va.excess_amount)}`:""} · status ${esc(va.status)} · attempts ${va.attempts}</div>`:`<div class="va">No virtual account issued yet. The account for the agreed amount appears after agreement.</div>`}</div>
 ${h.seller_notifications.map(n=>`<div class="release">${esc(n)}</div>`).join("")}
 </article>`;}
async function load(){
 try{
  const d=await (await fetch("/api/monitor")).json(), s=d.summary;
  document.getElementById("updated").textContent=new Date(d.generated_at).toLocaleTimeString();
  document.getElementById("kpis").innerHTML=`
   <div class="kpi gold"><div class="label"><span class="chip">${IC.wallet}</span>Sales today</div><div class="value">${fmt(s.sales_today_total)}</div><div class="note">${s.sales_today_count} verified order(s)</div></div>
   <div class="kpi green"><div class="label"><span class="chip">${IC.chat}</span>Active haggles</div><div class="value">${s.active_haggles}</div><div class="note">${s.conversations} conversation(s) total</div></div>
   <div class="kpi"><div class="label"><span class="chip">${IC.clock}</span>Awaiting payment</div><div class="value">${s.awaiting_payment}</div><div class="note">virtual account issued, awaiting agreed amount</div></div>
   <div class="kpi red"><div class="label"><span class="chip">${IC.shield}</span>Fake or wrong payments blocked</div><div class="value">${s.flagged_blocked}</div><div class="note">goods NOT released</div></div>
   <div class="kpi green"><div class="label"><span class="chip">${IC.check}</span>Verified and released</div><div class="value">${s.verified_total}</div><div class="note">provider confirmed, not screenshot</div></div>`;
  const releases=d.haggles.filter(h=>h.payment_status==="verified");
  const holds=d.haggles.filter(h=>h.payment_status==="flagged");
  const items=[...releases.map(h=>`<div class="item"><span>${IC.check} <b>Release goods</b> · ${esc(h.product)} ${fmt(h.agreed_price)} (${buyerName(h.buyer_id)})${h.refund_due?` · <b>Refund excess ${fmt(h.refund_due)} to buyer</b>`:""}</span><span class="badge verified">${h.refund_due?"verified, refund due":"provider verified"}</span></div>`),
   ...holds.map(h=>`<div class="item hold"><span>${IC.alert} <b>Hold goods</b> · ${esc(h.product||"order")} (${buyerName(h.buyer_id)}): fake or wrong payment blocked</span><span class="badge flagged">do not release</span></div>`)];
  document.getElementById("release").innerHTML=
   `<div class="inbox"><h2>${IC.inbox} Seller decisions (${items.length})</h2>${items.length?items.join(""):'<div class="clear">All clear. No release or hold decisions waiting.</div>'}</div>`;
  document.getElementById("haggles").innerHTML=d.haggles.length?d.haggles.map(haggleCard).join(""):'<div class="empty">No haggles yet. Click Load demo data or use the demo chat.</div>';
  document.getElementById("payments").innerHTML=d.payments.length?d.payments.map(paymentCard).join(""):'<div class="empty">No payments yet.</div>';
  document.getElementById("stock").innerHTML=(d.products||[]).length?d.products.map(p=>
   `<div class="event"><div><b>${esc(p.name)}</b> · ${fmt(p.asking_price)} · <b>${p.stock} in stock</b>${p.stock===0?" · out of stock":""}</div></div>`).join(""):'<div class="empty">No products. Add some on the Products page.</div>';
  document.getElementById("events").innerHTML=d.events.length?d.events.map(e=>
   `<div class="event ${esc(e.level)}"><time>${new Date(e.at).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}</time><div><b>${buyerName(e.buyer_id)}</b> ${esc(e.text)}</div></div>`).join(""):'<div class="empty">No events yet.</div>';
 }catch(err){document.getElementById("haggles").textContent="Monitor API unavailable: "+err;}
}
async function seed(){await fetch("/api/monitor/seed",{method:"POST"});load();}
let n=10; load();
setInterval(()=>{n--;if(n<=0){n=10;load();}document.getElementById("count").textContent=n;},1000);
</script></body></html>"""
