"""Credit rating scale utilities."""
import re

RATING_SCALE = [
    "D", "C", "CC", "CCC-", "CCC", "CCC+",
    "B-", "B", "B+", "BB-", "BB", "BB+",
    "BBB-", "BBB", "BBB+", "A-", "A", "A+",
    "AA-", "AA", "AA+", "AAA",
]

_SCALE_INDEX = {r: i for i, r in enumerate(RATING_SCALE)}


def _clean_rating(raw: str) -> str:
    """Strip agency prefix, outlook suffix, and special modifiers."""
    raw = raw.upper().strip()
    # Remove agency prefixes: "CRISIL ", "ICRA ", "CARE ", "INDIA RATINGS ", etc.
    raw = re.sub(r"^(CRISIL|ICRA|CARE|BRICKWORK|INDIA RATINGS|ACUITE)\s+", "", raw)
    # Remove outlook suffix: "/STABLE", "/POSITIVE", "/NEGATIVE", "/WATCH"
    raw = re.sub(r"/(STABLE|POSITIVE|NEGATIVE|WATCH|DEVELOPING|CREDIT WATCH)[^\s]*", "", raw)
    # Remove structured finance suffix: "(SO)", "(CE)", "(IS)"
    raw = re.sub(r"\s*\(.*?\)", "", raw)
    return raw.strip()


def normalize_rating(raw: str) -> str:
    """Return the base rating code (e.g. 'CRISIL BBB+/Stable' → 'BBB+')."""
    return _clean_rating(raw)


def rating_at_least(actual: str, minimum: str) -> bool:
    """
    Return True if actual credit rating >= minimum on RATING_SCALE.
    Both inputs may be raw strings with agency/outlook suffixes.
    """
    a = _clean_rating(actual)
    m = _clean_rating(minimum)
    if a not in _SCALE_INDEX:
        raise ValueError(f"Unrecognised rating: '{actual}' (cleaned: '{a}')")
    if m not in _SCALE_INDEX:
        raise ValueError(f"Unrecognised minimum rating: '{minimum}' (cleaned: '{m}')")
    return _SCALE_INDEX[a] >= _SCALE_INDEX[m]
