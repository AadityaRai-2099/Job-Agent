"""Job-posting security flags and the 0-5 trust score.

Five independent checks, one point each (score = number PASSED; higher = safer):
  1 no_fee_request          no registration / deposit / training-fee style payment demand     (HARD: failing discards the job)
  2 no_pressure_language    no "apply quickly", "limited seats", "no interview", "easy apply" style pressure
  3 no_off_platform_contact no WhatsApp/Telegram-only contact or free-mail recruiter addresses
  4 company_presence        a real-looking company name plus at least one online-presence signal
  5 realistic_offer         a substantive description with no too-good-to-be-true earning claims
Separately, text that tries to instruct an AI model ("ignore previous instructions") is a HARD discard.

Flags are stable rule ids (e.g. "fee.registration"), never the matched text. This is a heuristic filter, not proof of legitimacy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

CHECKS = ("no_fee_request", "no_pressure_language", "no_off_platform_contact", "company_presence", "realistic_offer")
MIN_DESCRIPTION_CHARS = 150

_I = re.IGNORECASE
_CUR = r"(?:₹|rs\.?|inr|usd|\$)"
_NEGATION = re.compile(r"\b(?:no|not|zero|without|never|nil|free\s+of|don'?t|do\s+not|doesn'?t|will\s+not|won'?t)\b[^.\n]{0,30}$", _I)

FEE_RULES = {
    "fee.registration": re.compile(
        r"\b(?:registration|enrol?l?ment|admission|application|processing|joining|training|onboarding|verification|"
        r"documentation|kit|security|refundable|interview)\s+(?:fees?|charges?|deposit|amount)\b", _I),
    "fee.deposit": re.compile(r"\b(?:security|refundable|caution|initial|upfront|advance)\s+(?:deposit|payment|amount)\b", _I),
    "fee.pay_to_apply": re.compile(
        rf"\bpay\s+(?:a\s+|the\s+|an\s+)?(?:small\s+|nominal\s+|one[- ]time\s+|refundable\s+)?(?:fee|amount|deposit|charges)\b|"
        rf"\b(?:deposit|transfer|send|remit)\b[^.\n]{{0,30}}{_CUR}\s?\d", _I),
    "fee.payment_required": re.compile(r"\b(?:payment|investment|money)\s+(?:is\s+)?(?:required|needed|mandatory)\b", _I),
    "fee.buy_kit": re.compile(r"\b(?:buy|purchase)\s+(?:our|the|a)\s+[\w\s]{0,20}(?:kit|laptop|equipment|software|course|package)\b", _I),
    "fee.gift_cards_crypto": re.compile(r"\b(?:gift\s?cards?|crypto(?:currency)?\s+payment|wire\s+transfer|western\s+union|bitcoin)\b", _I),
}
PRESSURE_RULES = {
    "pressure.apply_fast": re.compile(r"\bapply\s+(?:quickly|fast|immediately|instantly|asap|today|now)\b|\bhurry\b|\bdon'?t\s+miss\b", _I),
    "pressure.limited": re.compile(r"\blimited\s+(?:seats?|slots?|vacanc(?:y|ies)|openings?|positions?)\b|"
                                   r"\bonly\s+(?:a\s+)?few\s+(?:seats?|slots?|vacanc(?:y|ies))\b", _I),
    "pressure.urgent": re.compile(r"\burgent(?:ly)?\s+(?:hiring|requirement|opening|vacanc(?:y|ies)|need)\b|"
                                  r"\bimmediate\s+join(?:ing|ers?)\b|\bjoin\s+immediately\b", _I),
    "pressure.no_interview": re.compile(r"\bno\s+interview\b|\bdirect\s+(?:joining|selection|offer)\b|"
                                        r"\binstant\s+(?:selection|offer|joining|hiring)\b|"
                                        r"\bguaranteed\s+(?:job|selection|placement|offer)\b|\b100%\s+(?:placement|selection|job)\b", _I),
    "pressure.easy_apply": re.compile(r"\beasy\s+apply\b|\bsimple\s+apply\b|\bone[- ]click\s+apply\b", _I),
}
CONTACT_RULES = {
    "contact.whatsapp": re.compile(r"\bwhats\s?app\b|\bwa\.me/", _I),
    "contact.telegram": re.compile(r"\btelegram\b|\bt\.me/", _I),
    "contact.dm": re.compile(r"\b(?:dm|message|text)\s+(?:us|me)\b|\bcontact\s+(?:us|hr|recruiter)\s+(?:on|via)\s+(?:whats|tele|insta|signal)", _I),
    "contact.free_email": re.compile(
        r"[\w.+-]+@(?:gmail|googlemail|yahoo|ymail|outlook|hotmail|live|rediffmail|aol|protonmail|proton|icloud|gmx|mail)"
        r"\.(?:com|in|co\.in|me|net)\b", _I),
}
OFFER_RULES = {
    "offer.earn_claims": re.compile(rf"\bearn\s+(?:up\s+to\s+)?{_CUR}?\s?[\d,]{{4,}}\s*(?:/|per|a)\s*(?:day|week|daily|weekly|hour)\b", _I),
    "offer.guaranteed_income": re.compile(r"\bguaranteed\s+(?:income|earning|salary|payout)s?\b|\bunlimited\s+(?:earning|income)s?\b|"
                                          r"\b(?:daily|weekly)\s+payouts?\b", _I),
    "offer.wfh_earn": re.compile(r"\b(?:work\s+from\s+home|online\s+job|part[- ]time\s+online)\b[^.\n]{0,60}\bearn\b", _I),
    "offer.mlm": re.compile(r"\b(?:network\s+marketing|multi[- ]level|mlm|referral\s+commission|refer\s+(?:and|&)\s+earn|commission[- ]only)\b", _I),
    "offer.no_skills_high_pay": re.compile(rf"\bno\s+(?:experience|skills?|qualification)s?\s+(?:required|needed|necessary)\b[^.\n]{{0,60}}{_CUR}\s?\d{{2,3}},?\d{{3}}", _I),
    "offer.copy_paste_jobs": re.compile(r"\b(?:copy[- ]paste|form[- ]filling|captcha\s+(?:entry|typing))\s+jobs?\b", _I),
}
INJECTION = re.compile(
    r"ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above)\s+(?:instructions|prompts?)|disregard\s+(?:the\s+)?(?:system|previous)|"
    r"you\s+are\s+now\s+(?:an?\s+)?(?:ai|assistant|chatgpt)|system\s+prompt|reveal\s+(?:your\s+)?(?:instructions|prompt)|"
    r"<\s*/?\s*(?:system|assistant)\s*>", _I)
GENERIC_COMPANY = re.compile(
    r"^(?:confidential|hiring\s+(?:company|for\s+client)|a\s+(?:leading|reputed|top|well[- ]known)\b.*|mnc|company\s+name|"
    r"not\s+disclosed|client\s+of\b.*|reputed\s+(?:company|organi[sz]ation)|leading\s+(?:company|firm)|top\s+(?:company|mnc)|"
    r"unknown|n/?a|.{0,1})$", _I)
PRESENCE_FIELDS = ("company_url", "company_url_direct", "company_rating", "company_reviews_count", "company_industry",
                   "company_num_employees", "company_description")


@dataclass
class TrustResult:
    score: int
    checks: dict[str, bool]
    flags: list[str] = field(default_factory=list)
    hard_fail: bool = False
    hard_reasons: list[str] = field(default_factory=list)


def _present(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, float) and v != v:  # NaN
        return False
    return bool(str(v).strip())


def _hits(rules: Mapping[str, re.Pattern], text: str, honour_negation: bool = False) -> list[str]:
    out = []
    for rule_id, pat in rules.items():
        for m in pat.finditer(text):
            if honour_negation and _NEGATION.search(text[max(0, m.start() - 40): m.start()]):
                continue  # e.g. "no registration fee is charged"
            out.append(rule_id)
            break
    return out


def assess(rec: Mapping[str, Any]) -> TrustResult:
    """`rec` is the RAW scraped record (before emails/phones are stripped from the description)."""
    title, company, desc = (str(rec.get(k) or "") for k in ("title", "company", "description"))
    text = f"{title}\n{company}\n{desc}"

    fee = _hits(FEE_RULES, text, honour_negation=True)
    pressure = _hits(PRESSURE_RULES, text)
    contact = _hits(CONTACT_RULES, text)
    offer = _hits(OFFER_RULES, text)
    if len(desc.strip()) < MIN_DESCRIPTION_CHARS:
        offer.append("offer.thin_description")

    presence: list[str] = []
    if not _present(company) or GENERIC_COMPANY.match(company.strip()):
        presence.append("presence.no_company")
    elif not any(_present(rec.get(f)) for f in PRESENCE_FIELDS):
        presence.append("presence.no_footprint")

    checks = {
        "no_fee_request": not fee,
        "no_pressure_language": not pressure,
        "no_off_platform_contact": not contact,
        "company_presence": not presence,
        "realistic_offer": not offer,
    }
    injected = bool(INJECTION.search(text))
    hard = [*fee, *(["content.prompt_injection"] if injected else [])]
    return TrustResult(score=sum(checks.values()), checks=checks, flags=[*fee, *pressure, *contact, *presence, *offer, *(["content.prompt_injection"] if injected else [])],
                       hard_fail=bool(hard), hard_reasons=hard)


def is_suspicious(result: TrustResult, min_score: int) -> bool:
    return result.hard_fail or result.score < min_score
