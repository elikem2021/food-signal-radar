"""Keyword rules shared by the sources and by the no-LLM scorer."""
import re

FOOD_TERMS = [
    "food", "beverage", "dietary supplement", "ingredient", "allergen", "undeclared",
    "listeria", "salmonella", "e. coli", "botulism", "milk", "egg", "peanut", "tree nut",
    "soy", "wheat", "sesame", "fish", "shellfish", "seafood", "meat", "poultry", "dairy",
    "produce", "bakery", "snack", "juice", "spice", "sauce", "infant formula",
    "haccp", "fsma", "fsvp", "cgmp", "adulterat", "misbranded", "co-pack",
]

NEWS_TRIGGERS = [
    r"expan", r"new (facility|plant|site|market)", r"acqui(res|red|sition)", r"merger",
    r"(raises|raised|secures) .{0,20}\$", r"(gfsi|brc|sqf|fssc|ifs).{0,20}(certif|audit)",
    r"(fsma|haccp|fsvp).{0,30}(compliance|rule|require)",
    r"(supplier|sourcing|supply chain).{0,30}(risk|disrupt|change)",
    r"import.{0,20}(ban|refus|alert)", r"warning letter", r"co-?(manufactur|pack)",
    r"export.{0,20}(eu|europe|canada|asia|international)", r"recall",
]

NEWS_NOISE = [
    r"^(recipes?|cooking|how to|top \d+|best \d+)", r"\b(coupon|discount|giveaway)\b",
    r"podcast|webinar|opinion:|commentary:", r"\b(award|winner)s?\b",
]

HIRE_ROLES = r"(food safety|quality|fsqa|regulatory|supply chain quality)"

_RECALL_COMPANY = re.compile(
    r"^(.+?)\s+(?:voluntarily\s+)?(?:issues?|announces?|initiates?|expands?|recalls?)\b", re.I
)
_WARNING_COMPANY = [
    re.compile(r"warning letter to\s+([^,.(]+)", re.I),
    re.compile(r"^(.+?)\s+(?:receives?|gets?|hit with)\s+(?:an?\s+)?(?:FDA\s+)?warning", re.I),
]
_HIRE = re.compile(
    r"^(.+?)\s+(?:appoints?|names?|hires?|welcomes?|promotes?)\s+.+?\s+(?:as|to)\s+(.+)", re.I
)


def is_food(text: str) -> bool:
    t = text.lower()
    return any(term in t for term in FOOD_TERMS)


def is_news_trigger(title: str, body: str) -> bool:
    t = title.lower()
    if any(re.search(p, t) for p in NEWS_NOISE):
        return False
    text = f"{t} {body.lower()}"
    return any(re.search(p, text) for p in NEWS_TRIGGERS)


_BRAND = re.compile(r"^(.+?)\s+brand\b", re.I)


def recall_company(title: str) -> str:
    m = _RECALL_COMPANY.match(title) or _BRAND.match(title)
    return m.group(1).strip(" ,") if m else ""


def warning_company(title: str) -> str:
    for pattern in _WARNING_COMPANY:
        m = pattern.search(title)
        if m:
            return m.group(1).strip()
    return ""


def hire(title: str) -> tuple[str, str]:
    """Return (company, role) from headlines like 'Acme Foods Names Jo Ray as VP of Quality'."""
    m = _HIRE.match(title)
    if not m:
        return "", ""
    return m.group(1).strip(), m.group(2).split(" - ")[0].strip()
