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
                "pidgin": f"{quantity} x {product} na {u} each, total {p}, how much you fit pay?",
                "english": f"{quantity} x {product} at {u} each is {p} total, what can you pay?",
                "hausa": f"{quantity} x {product}, kowanne {u}, jimilla {p}, nawa za ka biya?",
                "igbo": f"{quantity} x {product}, nke obula {u}, ngukota {p}, ego ole ka i ga-akwu?",
                "yoruba": f"{quantity} x {product}, okan {u}, apapo {p}, elo ni o le san?",
            }[lang]
        return {
            "pidgin": self._pick(price, [
                f"The {product} na {p}, how much you fit pay?",
                f"For {product}, na {p}, wetin you fit do?",
                f"{product} na {p}, talk your price."]),
            "english": self._pick(price, [
                f"The {product} is {p}, what can you pay?",
                f"The {product} is {p}, make me an offer.",
                f"{product.capitalize()} goes for {p}, what works for you?"]),
            "hausa": f"{product} din {p} ne, nawa za ka biya?",
            "igbo": f"{product} bu {p}, ego ole ka i ga-akwu?",
            "yoruba": f"{product} naa je {p}, elo ni o le san?",
        }[lang]

    def counter(self, lang: str, price: int, final: bool = False) -> str:
        p = money(price)
        if final:
            return {
                "pidgin": f"My last price na {p}, I no fit go below am.",
                "english": f"My last price is {p}, I cannot go below that.",
                "hausa": f"Farashina na karshe {p} ne, ba zan sauka kasa ba.",
                "igbo": f"Onu ikpeazu m bu {p}, enweghi m ike ibelata ya.",
                "yoruba": f"Iye keyin mi ni {p}, mi o le lo ni isale yen.",
            }[lang]
        return {
            "pidgin": self._pick(price, [
                f"That one small, make we do {p}.",
                f"I hear you, come up small to {p}.",
                f"Your price too low, {p} go work.",
                f"Add something, {p} and we settle."]),
            "english": self._pick(price, [
                f"That's a bit low, let us do {p}.",
                f"I hear you, can we meet at {p}?",
                f"Your offer is a bit low, {p} works for both of us.",
                f"Come up a little and we have a deal at {p}."]),
            "hausa": self._pick(price, [
                f"Wannan kadan ne, mu yi {p}.",
                f"Na ji ka, mu hadu a {p}?",
                f"Farashinka ya yi kasa, {p} zai yi mana."]),
            "igbo": self._pick(price, [
                f"Nke ahu di ntakiri, ka anyi mee {p}.",
                f"Anurum gi, ka anyi zuko na {p}?",
                f"Onu gi di ntakiri, {p} ga-adiri anyi mma."]),
            "yoruba": self._pick(price, [
                f"Yen kere die, je ka se {p}.",
                f"Mo gbo e, je ka pade ni {p}?",
                f"Iye re kere die, {p} ma dara fun wa."]),
        }[lang]

    def prompt_offer(self, lang: str, product: str, price: int) -> str:
        p = money(price)
        return {
            "pidgin": f"The {product} na {p}, how much you fit pay?",
            "english": f"The {product} is {p}, what can you pay?",
            "hausa": f"{product} din {p} ne, nawa za ka biya?",
            "igbo": f"{product} bu {p}, ego ole ka i ga-akwu?",
            "yoruba": f"{product} naa je {p}, elo ni o le san?",
        }[lang]

    def agreed(self, lang: str, product: str, price: int, bank: str,
               account_name: str, account_number: str, reference: str) -> str:
        p = money(price)
        details = (f"\nBank: {bank}\nAccount name: {account_name}\n"
                   f"Account number: {account_number}\n"
                   f"Amount: {p} (exact amount)\nReference: {reference}")
        return {
            "pidgin": f"Deal, {product} na {p}, pay exactly {p} enter this account:{details}",
            "english": f"Deal, the {product} is yours for {p}, pay exactly {p} into this account:{details}",
            "hausa": f"An gama, {product} din naka ne a {p}, ka biya daidai {p} zuwa wannan asusun:{details}",
            "igbo": f"O zuola, {product} bu nke gi na {p}, kwuo kpamkpam {p} n'akaunt a:{details}",
            "yoruba": f"O ti pari, {product} naa di tire ni {p}, san gangan {p} si akanti yii:{details}",
        }[lang]

    def payment_flagged(self, lang: str, reasons: list[str]) -> str:
        joined = "; ".join(reasons)
        return {
            "pidgin": f"\u26a0\ufe0f Payment no confirm ({joined}), abeg pay the exact amount.",
            "english": f"\u26a0\ufe0f Payment not confirmed ({joined}), please pay the exact amount.",
            "hausa": f"\u26a0\ufe0f Ba a tabbatar da biyan ba ({joined}), ka biya daidai adadin.",
            "igbo": f"\u26a0\ufe0f Egosibeghi ugwo ({joined}), biko kwuo ego ziri ezi.",
            "yoruba": f"\u26a0\ufe0f A ko jeri si isanwo ({joined}), jowo san iye gangan.",
        }[lang]

    def flagged(self, lang: str, reasons: list[str]) -> str:
        joined = "; ".join(reasons)
        return {
            "pidgin": f"\u26a0\ufe0f Alert no match ({joined}), abeg send the correct alert.",
            "english": f"\u26a0\ufe0f That alert doesn't match ({joined}), please send the correct alert.",
            "hausa": f"\u26a0\ufe0f Alert din bai dace ba ({joined}), ka aiko da alert din da ya dace.",
            "igbo": f"\u26a0\ufe0f Alert ahu adabaghi ({joined}), biko ziputa alert ziri ezi.",
            "yoruba": f"\u26a0\ufe0f Alert naa ko baamu ({joined}), jowo fi alert to to ranse.",
        }[lang]

    def verified(self, lang: str, amount: int, sender: str,
                 excess: int = 0) -> str:
        p = money(amount)
        who = sender or "you"
        extra = ""
        if excess > 0:
            e = money(excess)
            extra = {
                "pidgin": f", seller go refund your extra {e}",
                "english": f", the seller will refund your excess {e}",
                "hausa": f", mai shago zai mayar maka da karin {e}",
                "igbo": f", onye na-ere ahia ga-eweghachi gi {e} kariri",
                "yoruba": f", olowo ile itaja yoo da {e} to ju pada",
            }[lang]
        return {
            "pidgin": f"\u2705 Payment confirmed, {p} don enter from {who}, oga go release your goods{extra}.",
            "english": f"\u2705 Payment confirmed, {p} received from {who}, the seller will release your goods{extra}.",
            "hausa": f"\u2705 An tabbatar da biyan, {p} ya shigo daga {who}, mai shago zai saki kayanka{extra}.",
            "igbo": f"\u2705 Egosila ugwo, {p} batara site n'aka {who}, onye na-ere ahia ga-ahapu ngwa gi{extra}.",
            "yoruba": f"\u2705 A ti jeri si isanwo, {p} ti wole lati odo {who}, olowo ile itaja yoo tu oja re sile{extra}.",
        }[lang]

    def walk_away(self, lang: str, product: str, price: int) -> str:
        p = money(price)
        return {
            "pidgin": f"No wahala, the {product} still dey here for {p} anytime you ready.",
            "english": f"No problem, the {product} is still here at {p} whenever you are ready.",
            "hausa": f"Babu matsala, {product} din yana nan a {p} duk lokacin da ka shirya.",
            "igbo": f"O nweghi nsogbu, {product} ga-adi ebe a na {p} mgbe obula i kwadobere.",
            "yoruba": f"Ko si wahala, {product} naa si wa nibi ni {p} nigbakugba ti o ba setan.",
        }[lang]

    def ask_alert_text(self, lang: str) -> str:
        return {
            "pidgin": "I no fit read that picture, abeg paste the alert text here.",
            "english": "I could not read that image, please paste the alert text here.",
            "hausa": "Ban iya karanta hoton ba, ka manna rubutun alert din a nan.",
            "igbo": "Enweghi m ike igu foto ahu, biko tinye okwu alert ahu ebe a.",
            "yoruba": "Mi o le ka aworan naa, jowo le oro alert naa mo ibi yii.",
        }[lang]

    def unknown_product(self, lang: str, catalogue_lines: str) -> str:
        return {
            "pidgin": f"I no get that one, na wetin dey be this:\n{catalogue_lines}",
            "english": f"I do not have that, here is what is available:\n{catalogue_lines}",
            "hausa": f"Ban da wannan, ga abin da ake da shi:\n{catalogue_lines}",
            "igbo": f"Enweghi m nke ahu, nke a bu ihe di:\n{catalogue_lines}",
            "yoruba": f"Mi o ni yen, eyi ni ohun ti o wa:\n{catalogue_lines}",
        }[lang]

    def out_of_stock(self, lang: str, product: str,
                     catalogue_lines: str) -> str:
        return {
            "pidgin": f"Sorry, {product} don finish, na wetin dey available be this:\n{catalogue_lines}",
            "english": f"Sorry, {product} is out of stock, here is what is available:\n{catalogue_lines}",
            "hausa": f"Yi hakuri, {product} ya kare, ga abin da ake da shi:\n{catalogue_lines}",
            "igbo": f"Ndo, {product} agwula, nke a bu ihe di:\n{catalogue_lines}",
            "yoruba": f"E ma binu, {product} ti tan, eyi ni ohun ti o wa:\n{catalogue_lines}",
        }[lang]

    def only_left(self, lang: str, stock: int) -> str:
        return {
            "pidgin": f" Na only {stock} remain.",
            "english": f" Only {stock} left.",
            "hausa": f" Guda {stock} kawai ya rage.",
            "igbo": f" Naanị {stock} fọdụrụ.",
            "yoruba": f" {stock} pere ni o ku.",
        }[lang]

    def deal_pending(self, lang: str, price: int) -> str:
        p = money(price)
        return {
            "pidgin": f"We don agree {p}, abeg pay exactly {p} enter the account.",
            "english": f"We already agreed {p}, please pay exactly {p} or say cancel.",
            "hausa": f"Mun yarda {p}, ka biya daidai {p} zuwa asusun.",
            "igbo": f"Anyi ekwenyela {p}, biko kwuo kpamkpam {p} n'akaunt ahu.",
            "yoruba": f"A ti gba {p}, jowo san gangan {p} si akanti naa.",
        }[lang]

    def done(self, lang: str) -> str:
        return {
            "pidgin": "That order don complete, tell me if you wan buy another thing.",
            "english": "That order is complete, tell me if you want something else.",
            "hausa": "Wannan odar ta cika, ka fada min idan kana son wani abu.",
            "igbo": "Iwu ahu ezuola, gwa m o buru na i choro ihe ozo.",
            "yoruba": "Oda yen ti pari, so fun mi ti o ba fe ohun miiran.",
        }[lang]


_NUMBER_RE = re.compile(r"\d[\d,]*")


def numbers_in(text: str) -> list[str]:
    """All digit groups in text, normalised (commas removed)."""
    return [n.replace(",", "") for n in _NUMBER_RE.findall(text)]
