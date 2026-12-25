from decimal import Decimal

def _slownie_kwota(amount: Decimal) -> str:
    zl = int(amount)
    gr = int((amount - Decimal(zl)) * 100)
    return f"{_num_to_words_pl(zl)} {gr:02d}/100"

UNITS = [
    "zero",
    "jeden",
    "dwa",
    "trzy",
    "cztery",
    "pięć",
    "sześć",
    "siedem",
    "osiem",
    "dziewięć",
]

TEENS = [
    "dziesięć",
    "jedenaście",
    "dwanaście",
    "trzynaście",
    "czternaście",
    "piętnaście",
    "szesnaście",
    "siedemnaście",
    "osiemnaście",
    "dziewiętnaście",
]

TENS = [
    "",
    "dziesięć",
    "dwadzieścia",
    "trzydzieści",
    "czterdzieści",
    "pięćdziesiąt",
    "sześćdziesiąt",
    "siedemdziesiąt",
    "osiemdziesiąt",
    "dziewięćdziesiąt",
]

HUND = [
    "",
    "sto",
    "dwieście",
    "trzysta",
    "czterysta",
    "pięćset",
    "sześćset",
    "siedemset",
    "osiemset",
    "dziewięćset",
]

def _num_to_words_pl(n: int) -> str:
    if n == 0:
        return "zero"
    if n < 0:
        return "minus " + _num_to_words_pl(-n)

    def trip(value):
        words = [HUND[value // 100]]
        rest = value % 100
        if 10 <= rest < 20:
            words.append(TEENS[rest - 10])
        else:
            words.append(TENS[rest // 10])
            if rest % 10:
                words.append(UNITS[rest % 10])
        return " ".join(filter(None, words))

    scales = (
        None,
        ("tysiąc", "tysiące", "tysięcy"),
        ("milion", "miliony", "milionów"),
        ("miliard", "miliardy", "miliardów"),
        ("bilion", "biliony", "bilionów"),
    )
    parts = []
    level = 0
    while n:
        n, group = divmod(n, 1000)
        if level >= len(scales):
            raise ValueError("Kwota przekracza obsługiwany zakres.")
        if group:
            if level == 0:
                parts.append(trip(group))
            else:
                forms = scales[level]
                if group == 1:
                    parts.append(forms[0])
                else:
                    if 2 <= group % 10 <= 4 and (not 12 <= group % 100 <= 14):
                        form = forms[1]
                    else:
                        form = forms[2]
                    parts.append(trip(group) + " " + form)
        level += 1
    return " ".join(reversed(parts))

def slownie_kwota(amount: Decimal) -> str:
    zl = int(amount)
    gr = int((amount - Decimal(zl)) * 100)
    return f"{_num_to_words_pl(zl)} {gr:02d}/100"
