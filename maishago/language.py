"""Rule-based phrasing layer for MaiShago.

Price decisions are made in :mod:`maishago.engine` (plain Python).  This
module only turns a decision into words.  An LLM provider (see
:mod:`maishago.llm`) may rephrase the text produced here, but it can never
change a price: the engine passes finished numbers in, and the LLM layer
validates that every number survives rephrasing.

English is the default. Templates also cover Pidgin, Hausa, Igbo and
Yoruba, used only when the buyer writes in that language.  The Hausa/Igbo/Yoruba lines
are simple, functional phrasing and should get a native-speaker review
before production use.
"""
from __future__ import annotations

import re

LANGUAGES = ("english", "pidgin", "hausa", "igbo", "yoruba")
DEFAULT_LANGUAGE = "english"


def money(amount: int) -> str:
    return f"\u20a6{amount:,}"


_PIDGIN_MARKERS = (
    "abeg", "how much be", "wetin", "dey", "na my", "i get", "oya",
    "wahala", "fit pay", "no wahala", "make we", "sharp sharp", "jare",
    "shey", "abi", "comot", "small small",
)
_HAUSA_MARKERS = (
    "sannu", "nawa ne", "nawa", "ina so", "zan biya", "kawo", "don allah",
    "lafiya", "yaya", "ina kwana", "ina wuni", "gaskiya", "kudin",
)
_IGBO_MARKERS = (
    "nnoo", "kedu", "ego ole", "biko", "daalu", "achoro m", "onu ahia",
    "ga-akwu", "ulo ahia", "ngwa ahia",
)
_YORUBA_MARKERS = (
    "bawo", "elo ni", "elo", "mo fe", "jowo", "ejo", "eseun", "se o",
    "owo mi", "ma binu", "dara", "kaabo", "eku",
)
_ENGLISH_MARKERS = (
    "how much is", "how much are", "how much does", "i can pay",
    "i will pay", "i'll pay", "i want to buy", "i would like",
    "my last price", "is my last", "let's do", "lets do", "hello",
    "good morning", "good afternoon", "good evening", "please",
    "thank you", "is it available", "what is the price",
    "can you reduce", "i accept", "i agree",
)


def detect_language_signal(text: str) -> str | None:
    """Language the buyer actually signalled, or None if neutral.

    Neutral messages (e.g. a bare "30k") carry no language signal, so
    the caller keeps the conversation language, English for a new
    buyer.  Another language is returned only on its own markers;
    explicit English markers switch a conversation back to English.
    """
    low = f" {text.lower()} "
    scores = {
        "pidgin": sum(m in low for m in _PIDGIN_MARKERS),
        "hausa": sum(m in low for m in _HAUSA_MARKERS),
        "igbo": sum(m in low for m in _IGBO_MARKERS),
        "yoruba": sum(m in low for m in _YORUBA_MARKERS),
    }
    best = max(scores, key=scores.get)
    if scores[best] > 0:
        return best
    if any(m in low for m in _ENGLISH_MARKERS):
        return "english"
    return None


def detect_language(text: str) -> str:
    """Very small marker-based detector; defaults to English."""
    return detect_language_signal(text) or DEFAULT_LANGUAGE


class Templates:
    """Finished-message templates per language.

    Every method receives already-decided values (prices, names, reasons)
    and returns text.  Swap this class for an LLM-backed phraser without
    touching negotiation logic.

    Fallback replies rotate through natural variants seeded by the
    decided price, so consecutive rounds do not read copy pasted even
    when no LLM key is configured.  Variant choice never changes a
    number, it only changes the words around it.
    """

    @staticmethod
    def _pick(price: int, options: list[str]) -> str:
        return options[(price // 500) % len(options)]

    def greeting(self, lang: str, catalogue_lines: str) -> str:
        return {
            "pidgin": f"Welcome! Na MaiShago be this, I dey sell for oga even when e dey sleep. Wetin you wan buy?\n{catalogue_lines}",
            "english": f"Welcome! This is MaiShago, selling for the shop owner even while they sleep. What would you like to buy?\n{catalogue_lines}",
            "hausa": f"Sannu! Ni ne MaiShago, ina sayarwa ga mai shago ko yana barci. Me kake so ka saya?\n{catalogue_lines}",
            "igbo": f"Nnoo! Abu m MaiShago, ana m ere ahia maka onye nwe ulo ahia obula mgbe o na-ehi ura. Kedu ihe i choro izu?\n{catalogue_lines}",
            "yoruba": f"Kaabo! Emi ni MaiShago, mo n ta fun olowo ile itaja paapaa nigba ti o ba sun. Kini o fe ra?\n{catalogue_lines}",
        }[lang]

    def quote(self, lang: str, product: str, price: int,
              quantity: int = 1, unit_price: int | None = None) -> str:
        p = money(price)
        if quantity > 1 and unit_price is not None:
            u = money(unit_price)
            return {
                "pidgin": f"{quantity} x {product} na {u} each, total na {p}. How much you fit pay for all?",
                "english": f"{quantity} x {product} at {u} each, that is {p} total. What can you pay for all of them?",
                "hausa": f"{quantity} x {product}, kowanne {u}, jimilla {p}. Nawa za ka iya biya duka?",
                "igbo": f"{quantity} x {product}, nke obula {u}, ngukota {p}. Ego ole ka i nwere ike ikwu maka ha niile?",
                "yoruba": f"{quantity} x {product}, okan {u}, apapo {p}. Elo ni o le san fun gbogbo won?",
            }[lang]
        return {
            "pidgin": self._pick(price, [
                f"The {product} na {p}. Na correct quality be this. How much you fit pay?",
                f"For the {product}, na {p} be the price. Talk wetin you fit do, make we reason am.",
                f"{product} dey here, na {p}. If that one heavy small, tell me your own price."]),
            "english": self._pick(price, [
                f"The {product} is {p}. It's good quality. What can you pay?",
                f"For the {product}, the price is {p}. Tell me what works for you and we can talk.",
                f"The {product} goes for {p}. If that is a stretch, make me an offer."]),
            "hausa": f"{product} din {p} ne. Kaya ne mai kyau. Nawa za ka iya biya?",
            "igbo": f"{product} bu {p}. O bu ezigbo ngwa ahia. Ego ole ka i nwere ike ikwu?",
            "yoruba": f"{product} naa je {p}. Ohun to dara ni. Elo ni o le san?",
        }[lang]

    def counter(self, lang: str, price: int, final: bool = False) -> str:
        p = money(price)
        if final:
            return {
                "pidgin": self._pick(price, [
                    f"Oya, my last price na {p}. I no fit go below that one, na final be this.",
                    f"Make I no lie give you, {p} na my last price. Below that one no go work."]),
                "english": self._pick(price, [
                    f"My final price is {p}. I can't go below that.",
                    f"I will be honest with you, {p} is my last price. I cannot go lower than that."]),
                "hausa": f"Farashina na karshe shi ne {p}. Ba zan iya sauka kasa da haka ba.",
                "igbo": f"Onu ahia ikpeazu m bu {p}. Enweghi m ike ibelata ya karia nke a.",
                "yoruba": f"Iye ti o keyin mi ni {p}. Mi o le lo ni isale yen.",
            }[lang]
        return {
            "pidgin": self._pick(price, [
                f"Ah, that one small o. Make we do {p}, you go enjoy am well well.",
                f"I hear you, but e never reach. Come up small make we meet for {p}.",
                f"No be say I no wan sell, your price just too low. {p} go work for both of us.",
                f"Abeg add something on top. If you fit do {p}, we don settle be that."]),
            "english": self._pick(price, [
                f"That's a bit low. Let's do {p}, it is worth it.",
                f"I hear you, but that is not quite there yet. Can we meet at {p}?",
                f"I want to sell it to you, your offer is just a bit low. {p} works for both of us.",
                f"Come up a little and we have a deal at {p}."]),
            "hausa": self._pick(price, [
                f"Ai wannan kadan ne. Mu yi {p}, za ka ji dadinsa.",
                f"Na ji ka, amma bai kai ba tukuna. Mu hadu a {p}?",
                f"Ina son sayar maka, amma farashinka ya yi kasa. {p} zai yi mana duka."]),
            "igbo": self._pick(price, [
                f"Nke ahu di ntakiri. Ka anyi mee {p}, o ga-amasi gi nke oma.",
                f"Anurum gi, mana o erubeghi. Ka anyi zuko na {p}?",
                f"Achorom ire gi ya, onu gi di ntakiri. {p} ga-adiri anyi abuo mma."]),
            "yoruba": self._pick(price, [
                f"Ah, yen kere die. Je ka se {p}, o ma gbadun re.",
                f"Mo gbo e, sugbon ko ti to. Je ka pade ni {p}?",
                f"Mo fe ta fun e, iye re kere die. {p} ma dara fun awa mejeeji."]),
        }[lang]

    def prompt_offer(self, lang: str, product: str, price: int) -> str:
        p = money(price)
        return {
            "pidgin": self._pick(price, [
                f"The {product} still dey for {p}. How much you fit pay? Talk your price make we settle.",
                f"We still dey on top the {product} matter, na {p} be my price. Wetin be your own?"]),
            "english": self._pick(price, [
                f"The {product} is still available at {p}. What price can you pay?",
                f"We are still on the {product} at {p} from my side. What is your best offer?"]),
            "hausa": f"{product} din yana nan a {p}. Nawa za ka iya biya?",
            "igbo": f"{product} ka di na {p}. Ego ole ka i nwere ike ikwu?",
            "yoruba": f"{product} naa si wa ni {p}. Elo ni o le san?",
        }[lang]

    def agreed(self, lang: str, product: str, price: int, bank: str,
               account_name: str, account_number: str, reference: str) -> str:
        p = money(price)
        details = (f"\nBank: {bank}\nAccount name: {account_name}\n"
                   f"Account number: {account_number}\n"
                   f"Amount: {p} (exact amount)\nReference: {reference}")
        return {
            "pidgin": f"Deal! {product} na {p} for you. Pay exactly {p} enter this one-time virtual account. Confirmation go come automatically, no screenshot needed:{details}",
            "english": f"Deal! The {product} is yours for {p}. Pay exactly {p} into this one-time virtual account. Confirmation comes automatically, no screenshot needed:{details}",
            "hausa": f"An gama! {product} din naka ne a {p}. Ka biya daidai {p} zuwa wannan asusun na musamman. Tabbatarwa zai zo da kansa, ba sai ka aiko da screenshot ba:{details}",
            "igbo": f"O zuola! {product} bu nke gi na {p}. Kwuo kpamkpam {p} n'akaunt a. Nkwenye ga-abia n'onwe ya, i choghi izipu foto:{details}",
            "yoruba": f"O ti pari! {product} naa di tire ni {p}. San gangan {p} si akanti pataki yii. Ijeri yoo wa funrare, ko nilo foto:{details}",
        }[lang]

    def payment_flagged(self, lang: str, reasons: list[str]) -> str:
        joined = "; ".join(reasons)
        return {
            "pidgin": f"\u26a0\ufe0f Payment no confirm: {joined}. Goods never release. Abeg pay the exact amount enter the virtual account.",
            "english": f"\u26a0\ufe0f Payment not confirmed: {joined}. The goods won't be released yet. Please pay the exact amount into the virtual account.",
            "hausa": f"\u26a0\ufe0f Ba a tabbatar da biyan ba: {joined}. Ba za a saki kaya ba tukuna. Ka biya daidai adadin zuwa asusun.",
            "igbo": f"\u26a0\ufe0f Egosibeghi ugwo: {joined}. Agaghi ahapu ngwa ahia ugbu a. Biko kwuo ego ziri ezi n'akaunt ahu.",
            "yoruba": f"\u26a0\ufe0f A ko jeri si isanwo: {joined}. A ko ti tu oja sile. Jowo san iye gangan si akanti naa.",
        }[lang]

    def flagged(self, lang: str, reasons: list[str]) -> str:
        joined = "; ".join(reasons)
        return {
            "pidgin": f"\u26a0\ufe0f Alert no match: {joined}. I never confirm payment, so goods never release. Abeg check am and send the correct alert.",
            "english": f"\u26a0\ufe0f That alert doesn't match: {joined}. Payment is not confirmed, so the goods won't be released yet. Please check and send the correct alert.",
            "hausa": f"\u26a0\ufe0f Alert din bai dace ba: {joined}. Ban tabbatar da biyan ba, don haka ba za a saki kaya ba tukuna. Ka duba ka aiko da alert din da ya dace.",
            "igbo": f"\u26a0\ufe0f Alert ahu adabaghi: {joined}. Egosibeghi m na ugwo ahu batara, ya mere agaghi ahapu ngwa ahia ugbu a. Biko lelee ya ziputa alert ziri ezi.",
            "yoruba": f"\u26a0\ufe0f Alert naa ko baamu: {joined}. Mi o ti jeri si isanwo, nitori naa a ko ti tu oja sile. Jowo ye e wo ki o fi alert to to ranse.",
        }[lang]

    def verified(self, lang: str, amount: int, sender: str,
                 excess: int = 0) -> str:
        p = money(amount)
        who = sender or "you"
        base = {
            "pidgin": f"\u2705 Payment confirmed! {p} don enter from {who}. Oga go release your goods now. Thank you!",
            "english": f"\u2705 Payment confirmed! {p} received from {who}. The seller will release your goods now. Thank you!",
            "hausa": f"\u2705 An tabbatar da biyan! {p} ya shigo daga {who}. Mai shago zai saki kayanka yanzu. Na gode!",
            "igbo": f"\u2705 Egosila ugwo! {p} batara site n'aka {who}. Onye na-ere ahia ga-ahapu ngwa gi ugbu a. Daalu!",
            "yoruba": f"\u2705 A ti jeri si isanwo! {p} ti wole lati odo {who}. Olowo ile itaja yoo tu oja re sile bayii. E seun!",
        }[lang]
        if excess > 0:
            e = money(excess)
            base += " " + {
                "pidgin": f"You pay extra {e} join. Seller go refund the extra {e} give you.",
                "english": f"You paid {e} extra. The seller will refund the excess {e} to you.",
                "hausa": f"Ka biya karin {e}. Mai shago zai mayar maka da karin {e}.",
                "igbo": f"I kwuru {e} kariri. Onye na-ere ahia ga-eweghachi gi {e} kariri ahu.",
                "yoruba": f"O san {e} ju. Olowo ile itaja yoo da {e} to ju pada fun o.",
            }[lang]
        return base

    def walk_away(self, lang: str, product: str, price: int) -> str:
        p = money(price)
        return {
            "pidgin": f"No wahala at all. The {product} still dey here for {p} anytime you ready. Just hail me.",
            "english": f"No problem at all. The {product} will still be here at {p} whenever you're ready. Just message me.",
            "hausa": f"Babu matsala. {product} din yana nan a {p} duk lokacin da ka shirya. Ka yi min magana kawai.",
            "igbo": f"O nweghi nsogbu. {product} ga-adi ebe a na {p} mgbe obula i kwadobere. Zitere m ozi.",
            "yoruba": f"Ko si wahala. {product} naa si wa nibi ni {p} nigbakugba ti o ba setan. Fi ranse si mi nikan.",
        }[lang]

    def ask_alert_text(self, lang: str) -> str:
        return {
            "pidgin": "I no fit read that picture well. Abeg copy the alert text paste am here make I confirm your payment.",
            "english": "I couldn't read that image clearly. Please paste the alert text here so I can confirm your payment.",
            "hausa": "Ban iya karanta hoton sosai ba. Ka kwafi rubutun alert din ka manna shi a nan in tabbatar da biyanka.",
            "igbo": "Enweghi m ike igu foto ahu nke oma. Biko deputa okwu alert ahu tinye ya ebe a ka m gosi ugwo gi.",
            "yoruba": "Mi o le ka aworan naa daadaa. Jowo daakopa oro alert naa ki o le e mo ibi yii ki n le jeri si isanwo re.",
        }[lang]

    def unknown_product(self, lang: str, catalogue_lines: str) -> str:
        return {
            "pidgin": f"I no get that one for shop. Na wetin dey be this:\n{catalogue_lines}",
            "english": f"I don't have that in the shop. Here's what's available:\n{catalogue_lines}",
            "hausa": f"Ban da wannan a shagon. Ga abin da ake da shi:\n{catalogue_lines}",
            "igbo": f"Enweghi m nke ahu n'ulo ahia. Nke a bu ihe di:\n{catalogue_lines}",
            "yoruba": f"Mi o ni yen ninu ile itaja. Eyi ni ohun ti o wa:\n{catalogue_lines}",
        }[lang]

    def out_of_stock(self, lang: str, product: str,
                     catalogue_lines: str) -> str:
        return {
            "pidgin": f"Sorry, {product} don finish for shop, e no dey stock now. Na wetin dey available be this:\n{catalogue_lines}",
            "english": f"Sorry, {product} is out of stock right now. Here is what is available:\n{catalogue_lines}",
            "hausa": f"Yi hakuri, {product} ya kare, babu shi a stock yanzu. Ga abin da ake da shi:\n{catalogue_lines}",
            "igbo": f"Ndo, {product} agwula, o dighi na stock ugbu a. Nke a bu ihe di:\n{catalogue_lines}",
            "yoruba": f"E ma binu, {product} ti tan, ko si ni stock bayi. Eyi ni ohun ti o wa:\n{catalogue_lines}",
        }[lang]

    def only_left(self, lang: str, stock: int) -> str:
        return {
            "pidgin": f" Na only {stock} remain for stock, so na that quantity I fit sell you.",
            "english": f" Only {stock} left in stock, so that is the most I can sell you.",
            "hausa": f" Guda {stock} kawai ya rage a stock, shi ne mafi yawan da zan iya sayar maka.",
            "igbo": f" Naanị {stock} fọdụrụ na stock, nke ahụ bụ ihe kacha m nwere ike ire gị.",
            "yoruba": f" {stock} pere ni o ku ni stock, iyẹn ni pupo ti mo le ta fun ọ.",
        }[lang]

    def deal_pending(self, lang: str, price: int) -> str:
        p = money(price)
        return {
            "pidgin": f"Deal don already agree for {p}. Pay exactly {p} enter the virtual account, or talk 'cancel' make we renegotiate.",
            "english": f"We already agreed {p}. Please pay exactly {p} into the virtual account, or say 'cancel' to renegotiate.",
            "hausa": f"Mun riga mun yarda {p}. Ka biya daidai {p} zuwa asusun, ko ka ce 'cancel' mu sake tattaunawa.",
            "igbo": f"Anyi ekwenyela {p}. Biko kwuo kpamkpam {p} n'akaunt ahu, ma obu kwuo 'cancel' ka anyi kparita uka ozo.",
            "yoruba": f"A ti gba {p}. Jowo san gangan {p} si akanti naa, tabi so 'cancel' ki a tun se idunadura.",
        }[lang]

    def done(self, lang: str) -> str:
        return {
            "pidgin": "That order don complete. If you wan buy another thing, just tell me.",
            "english": "That order is complete. If you'd like to buy something else, just tell me.",
            "hausa": "Wannan odar ta cika. Idan kana son sayen wani abu, ka fada min kawai.",
            "igbo": "Iwu ahu ezuola. O buru na i choro izu ihe ozo, gwa m.",
            "yoruba": "Oda yen ti pari. Ti o ba fe ra ohun miiran, so fun mi nikan.",
        }[lang]


_NUMBER_RE = re.compile(r"\d[\d,]*")


def numbers_in(text: str) -> list[str]:
    """All digit groups in text, normalised (commas removed)."""
    return [n.replace(",", "") for n in _NUMBER_RE.findall(text)]
