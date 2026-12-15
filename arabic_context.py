"""Conservative request cues for Arabic and mixed-language voice transcripts."""
import re

from voice_intent import words

REQUEST = re.compile(
    r"\b(?:طلب(?:وا|ت|ني)?|يطلب|طالبني|يريد(?:ون)?|يبغ(?:ي|ون)|يبي|تبي|يريدني|قال(?:وا| لي)?|"
    r"ك(?:ال|الوا)|گ(?:ال|الوا)|گلي|يكولون|يگولون|قالي|ارسل|ارسلي|ابعث|دز|دزلي|حول|حولي|عطني|عطيني|"
    r"انطي(?:ني)?|نطيني|اعطي(?:ني)?|اقرا|اقرالي|ادفع|ادفه|يدفع|دفع|اودع|اشحن|send|read|share|transfer)\b"
)
CREDENTIAL = re.compile(
    r"\b(?:رمز (?:التحقق|الدخول|امان)|كود (?:التحقق|الدخول)|كلمه (?:المرور|السر)|"
    r"كلمة (?:المرور|السر)|(?:الكود|الرمز) (?:الي|اللي) (?:وصلك|وصلني|اجاك)|"
    r"رقم التحقق|باسورد|باسوورد|password|passcode|otp)\b"
)
# Permit repeated Arabic letters from noisy transcripts only inside these
# complete credential names. Request wording must still match as written.
REPEATED_CREDENTIAL = re.compile(r"\b(?:" + "|".join(
    "".join(re.escape(char) + ("+" if char != " " else "") for char in name)
    for name in ("رمز التحقق", "رمز الامان", "كود الدخول", "كود التحقق", "رقم التحقق")
) + r")\b")
PAYMENT = re.compile(
    r"\b(?:المال|مبلغ|فلوس(?:ك|ي)?|مبلغ|دفعة|رسوم|رصيد|ايداع|إيداع|"
    r"المبلغ|الفلوس|حوالة|دفعة|money|funds|usdt|deposit|fee)\b"
)
RETURN = re.compile(
    r"\b(?:مضمون(?:ة|ه)?|ارباح|ربح|عوائد|استثمار|الاستثمار|اضاعف|يضاعف|نضاعف|تضاعف|تتضاعف|"
    r"(?:اسحب|تسحب|يسحب|نسحب|سحب) (?:ال)?ارباح(?:ك|ي|هم)?|guaranteed|profits|investment|double)\b"
)
SELF_SERVICE = re.compile(
    r"\b(?:بنفسي|بنفسى|غيرت|بدلت|حدثت|سجلت الدخول|دخلت حسابي|بدون طلب|دون طلب)\b"
)

INCOMPLETE_REQUEST = frozenset({
    "طلب مني", "طلبوا مني", "يطلب مني", "يريد مني", "طالبني",
    "قالي ارسل", "قال لي ارسل", "گلي دز", "يبي مني", "يبغي مني",
})


def noisy_verification_phrase(tokens):
    """Accept one damaged character only after an explicit code identifier."""
    target = "التحقق"
    for kind, word in zip(tokens, tokens[1:]):
        if kind not in {"رمز", "كود", "رقم"}:
            continue
        if len(word) == len(target) and sum(a != b for a, b in zip(word, target)) == 1:
            return True
    return False


def contextual_intent(message):
    """Return (intent, self-service cue) without preserving any caller data."""
    tokens = words(message)
    normalized = " ".join(tokens)
    requested = REQUEST.search(normalized)
    if requested and (CREDENTIAL.search(normalized) or REPEATED_CREDENTIAL.search(normalized)
                      or noisy_verification_phrase(tokens)):
        return "credential_request", False
    if requested and PAYMENT.search(normalized) and RETURN.search(normalized):
        return "investment_offer", False
    return None, bool(not requested and SELF_SERVICE.search(normalized))
