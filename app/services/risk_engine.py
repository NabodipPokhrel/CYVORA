"""Deterministic, explainable warning signals; scores are not probabilities."""
from dataclasses import dataclass
import re
import unicodedata

import phonenumbers
from email_validator import EmailNotValidError, validate_email

from app.services.url_checker import parse_target, static_url_signals


@dataclass(frozen=True)
class Signal:
    key: str
    title: str
    reason: str
    weight: int


def result(kind, signals=(), observations=(), *, coverage="Limited", extra=None):
    unique = {}
    for signal in signals:
        if isinstance(signal, dict):
            signal = Signal(**signal)
        if signal.key not in unique or unique[signal.key].weight < signal.weight:
            unique[signal.key] = signal
    ordered = sorted(unique.values(), key=lambda x: -x.weight)
    score = min(100, sum(s.weight for s in ordered))
    verdict = "HIGH RISK" if score >= 70 else "SUSPICIOUS" if score >= 30 else "NO STRONG RED FLAGS"
    if score >= 70:
        actions = ["Do not send money, credentials or verification codes.", "Stop interacting and verify through an official channel you find independently.", "If you already shared information, contact the affected provider promptly and preserve evidence."]
    elif score >= 30:
        actions = ["Pause before replying, paying or opening links.", "Verify the sender through a trusted, independent contact.", "Never disclose OTPs, passwords, PINs or recovery codes."]
    else:
        actions = ["A low score is not proof of safety or identity.", "Verify unexpected requests independently before acting.", "Keep credentials, verification codes and personal information private."]
    return {"kind": kind, "score": score, "verdict": verdict,
            "coverage": coverage, "signals": [{"title":s.title,"reason":s.reason,"weight":s.weight} for s in ordered[:5]],
            "observations": list(dict.fromkeys(observations))[:8], "actions": actions,
            "disclaimer": "Heuristic warning score, not a measured fraud probability. No identity, sender history or compromise status is verified.",
            "details": extra or {}}


def normalize_text(text):
    return unicodedata.normalize("NFKC", text).casefold()


# English and Nepali phrases; each category scores once.
RULES = [
    ("secret", "Sensitive information requested", "A request appears to involve a password, PIN or verification code.", 42,
     r"(?:share|send|tell|provide|enter|reply|confirm|give|submit|verify|पठाउनु|पठाउ|दिनु|दिनुहोस्|हाल्नु|बताउनु).{0,35}(?:\botp\b|\bpin\b|password|verification code|one.time code|पासवर्ड|ओटीपी|कोड|पिन)|(?:\botp\b|\bpin\b|password|verification code|one.time code|पासवर्ड|ओटीपी|कोड|पिन).{0,35}(?:share|send|tell|provide|enter|reply|confirm|give|submit|पठाउनु|पठाउ|दिनु|दिनुहोस्|हाल्नु|बताउनु)"),
    ("urgency", "Pressure to act quickly", "Urgent deadlines or threats may discourage independent verification.", 20,
     r"\b(?:act now|urgent|immediately|last chance|within \d+ (?:minutes?|hours?)|expires? today|account (?:will be |is )?(?:blocked|suspended|closed)|final warning)\b|तुरुन्त|तत्काल|अन्तिम मौका|खाता बन्द|अहिले नै|समय सकिँदै"),
    ("payment", "Upfront payment request", "The message mentions an advance payment or processing/registration fee.", 32,
     r"\b(?:advance (?:fee|payment)|processing fee|registration fee|pay (?:the |a )?fee|pay first|deposit first|upfront (?:fee|payment)|activation fee|release fee)\b|अग्रिम (?:शुल्क|रकम|भुक्तानी)|दर्ता शुल्क|पहिले पैसा|पहिले भुक्तानी|प्रोसेसिङ शुल्क"),
    ("reward", "Unexpected prize or financial offer", "Unexpected winnings, guaranteed returns or exaggerated offers deserve verification.", 20,
     r"\b(?:you (?:have )?won|lottery|claim (?:your |the )?prize|guaranteed returns?|double your money|free money|claim (?:your |the )?reward|exclusive scholarship)\b|चिठ्ठा|लटरी|पुरस्कार जित|पैसा दोब्बर|निःशुल्क पैसा|छात्रवृत्ति पक्का"),
    ("remote", "Remote access or unsafe installation", "Requests to install remote-control software or an APK can put accounts at risk.", 36,
     r"\b(?:anydesk|teamviewer|remote access|install (?:this |the )?apk|download (?:this |the )?apk|screen sharing|share your screen)\b|स्क्रिन सेयर|एप इन्स्टल"),
    ("secrecy", "Secrecy or intimidation", "Pressure to keep the interaction secret or threats of arrest are warning signs.", 24,
     r"\b(?:do not tell anyone|don't tell anyone|keep this secret|arrest warrant|police case|you will be arrested|blackmail)\b|कसैलाई नभन्नु|गोप्य राख्नु|पक्राउ गर्ने"),
    ("account", "Banking or wallet information requested", "Requests for card or bank credentials can be harmful.", 30,
     r"(?:share|send|enter|provide|confirm|verify|पठाउनु|दिनुहोस्).{0,45}(?:card number|\bcvv\b|bank details|bank credentials|wallet details|कार्ड नम्बर|खाता विवरण)"),
]

URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+|\b(?:bit\.ly|tinyurl\.com|t\.co|rebrand\.ly)/[^\s<>\"']+", re.I)
NEGATED_SECRET = re.compile(r"(?:never|do not|don't|not to)\s+(?:ever\s+)?(?:share|send|tell|provide|give|enter).{0,25}(?:\botp\b|\bpin\b|password|verification code)|(?:ओटीपी|पासवर्ड|पिन).{0,20}(?:नदिनु|नपठाउनु|नभन्नु|नगर्नु)", re.I)


def message_signals(text):
    normalized = normalize_text(text)
    # Avoid assigning the secret-request score to explicit safety warnings.
    checked_secret = NEGATED_SECRET.sub(" ", normalized)
    found = []
    observations = []
    for key, title, reason, weight, pattern in RULES:
        target = checked_secret if key == "secret" else normalized
        if re.search(pattern, target, re.S):
            found.append(Signal(key, title, reason, weight))
    links = list(dict.fromkeys(URL_RE.findall(text)))[:3]
    if links:
        observations.append("Message contains link(s); their destinations were not opened.")
        if found:
            found.append(Signal("link_in_context", "Link alongside warning signs", "A link appears together with other warning patterns.", 12))
        for link in links:
            try:
                target = parse_target(link.rstrip(".,);]!?"))
                found.extend(Signal(**s) for s in static_url_signals(target))
            except ValueError:
                continue
    if not found:
        observations.append("No strong warning patterns were matched in the supplied text.")
    return found, observations


def scan_message(text, kind="message", extra=None):
    signals, observations = message_signals(text)
    return result(kind, signals, observations, coverage="Moderate" if len(signals) >= 2 else "Limited", extra=extra)


def scan_phone(value, context=""):
    signals = []
    observations = []
    try:
        parsed = phonenumbers.parse(value, "NP")
        possible = phonenumbers.is_possible_number(parsed)
        valid = phonenumbers.is_valid_number(parsed)
        if not possible:
            signals.append(Signal("number_format", "Implausible number format", "The number length or numbering pattern is not plausible.", 35))
        elif not valid:
            signals.append(Signal("number_format", "Number format not validated", "The number is possible in length but does not match a known numbering range.", 30))
        else:
            region = phonenumbers.region_code_for_number(parsed) or "Unknown"
            observations.append(f"Number matches a known numbering format (region code: {region}).")
    except phonenumbers.NumberParseException:
        signals.append(Signal("number_format", "Unrecognized number format", "The supplied number could not be interpreted as a telephone number.", 35))
    if context.strip():
        more, notes = message_signals(context)
        signals.extend(more)
        observations.extend(notes)
    observations.append("Format alone cannot reveal whether the caller is new, spoofed or an actual account owner.")
    return result("phone", signals, observations, coverage="Moderate" if context.strip() and len(signals) >= 2 else "Limited")


def scan_email(value, context="", mx_lookup=None):
    signals = []
    observations = []
    details = {}
    try:
        address = validate_email(value.strip(), check_deliverability=False)
        observations.append("Email address syntax is valid; mailbox existence and identity are not verified.")
        domain = address.ascii_domain
        if domain.startswith("xn--") or ".xn--" in domain:
            signals.append(Signal("idn", "Internationalized email domain", "Inspect the displayed domain carefully; internationalized domains can be legitimate.", 12))
        if mx_lookup:
            mx = mx_lookup(domain)
            details["mail_dns"] = mx
            if mx["status"] == "nxdomain":
                signals.append(Signal("mail_dns", "Email domain does not resolve", "DNS reported no such domain; check for typos or impersonation.", 45))
            elif mx["status"] == "null_mx":
                signals.append(Signal("mail_dns", "Domain declares no incoming mail", "The domain publishes a null MX record; it is not intended to accept email.", 32))
            elif mx["status"] == "ok":
                observations.append("Domain publishes DNS mail exchange records; this does not verify the specific mailbox.")
            else:
                observations.append(mx["message"])
    except EmailNotValidError:
        signals.append(Signal("email_format", "Invalid email address", "The address does not pass syntax validation.", 40))
    if context.strip():
        more, notes = message_signals(context)
        signals.extend(more); observations.extend(notes)
    return result("email", signals, observations, coverage="Moderate" if context.strip() and len(signals) >= 2 else "Limited", extra=details)


def scan_url(value, context=""):
    try:
        target = parse_target(value)
        signals = [Signal(**s) for s in static_url_signals(target)]
        notes = ["URL syntax checked. No webpage was visited and its reputation is not known."]
        if target.inferred:
            notes.append("HTTPS was assumed because no scheme was entered.")
    except ValueError as exc:
        signals = [Signal("url_format", "Unsupported or malformed URL", str(exc), 40)]
        notes = []
    if context.strip():
        more, extra = message_signals(context)
        signals.extend(more); notes.extend(extra)
    return result("url", signals, notes, coverage="Moderate" if len(signals) >= 2 else "Limited")
