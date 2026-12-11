"""Small local intent model trained on repository-owned synthetic examples."""
from collections import Counter
from math import exp, log
import re
import unicodedata

TRAINING = {
    "credential_request": (
        "someone asked for the verification code from my bank",
        "they want my login password and passcode",
        "they requested the one time authentication code",
        "a caller needs my security token to unlock my account",
        "طلب مني رمز التحقق المرسل من البنك",
        "يريد كلمة المرور ورمز الدخول للحساب",
        "طلب مني كود التحقق لمرة واحدة",
        "طالبني بكلمة السر ورقم الدخول لتفعيل الحساب",
    ),
    "investment_offer": (
        "guaranteed profits if i deposit money now",
        "promise of investment returns through a trading platform",
        "send funds to unlock my investment profits",
        "crypto opportunity promises to double my money",
        "وعدني بأرباح مضمونة إذا أودعت المال",
        "منصة تداول تعرض عوائد استثمار مضمونة",
        "طلب تحويل المال لسحب أرباح الاستثمار",
        "فرصة استثمار تقول سوف تضاعف أموالي",
    ),
    "general_message": (
        "our team meeting starts tomorrow morning",
        "the package delivery is scheduled for today",
        "my bank sent a monthly statement with no request",
        "i changed my password myself in the official app",
        "موعد اجتماع الفريق صباح الغد",
        "تم تحديد موعد تسليم الطرد اليوم",
        "أرسل البنك كشف الحساب الشهري دون طلب",
        "غيرت كلمة المرور بنفسي من التطبيق الرسمي",
    ),
}
ARABIC = re.compile(r"[\u0621-\u064a]")
ARABIC_MARKS = re.compile(r"[\u0640\u064b-\u065f\u0670]")
NORMALIZE_ARABIC = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي"})


def words(message):
    clean = unicodedata.normalize("NFKC", message).casefold()
    clean = ARABIC_MARKS.sub("", clean).translate(NORMALIZE_ARABIC)
    return re.findall(r"[^\W\d_]+", clean, re.UNICODE)


class IntentModel:
    """Multinomial Naive Bayes with Laplace smoothing and abstention."""

    def __init__(self, training, features=words):
        self.features = features
        self.counts = {label: Counter(word for example in examples for word in features(example))
                       for label, examples in training.items()}
        self.vocabulary = set().union(*self.counts.values())
        self.denominators = {label: sum(count.values()) + len(self.vocabulary)
                             for label, count in self.counts.items()}

    def predict(self, message):
        known = Counter(word for word in self.features(message) if word in self.vocabulary)
        if len(known) < 2:
            return None
        scores = {label: sum(min(frequency, 2) * log((count[word] + 1) / self.denominators[label])
                             for word, frequency in known.items())
                  for label, count in self.counts.items()}
        best = max(scores, key=scores.get)
        relative = 1 / sum(exp(score - scores[best]) for score in scores.values())
        return best if relative >= 0.75 else None


MODEL = IntentModel(TRAINING)
