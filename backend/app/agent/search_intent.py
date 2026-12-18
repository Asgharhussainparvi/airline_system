import re
from calendar import month_name
from datetime import date, datetime, timedelta, timezone


ROUND_TRIP = re.compile(
    r"\b(?:round[- ]?trips?|return flights?|returning|return\s+on|both (?:flight )?legs)\b",
    re.IGNORECASE,
)
ONE_WAY_ONLY = re.compile(r"\b(?:no|without (?:a )?) return flights?\b", re.IGNORECASE)
NONSTOP = re.compile(
    r"\b(?:non[- ]?stop|direct flights?|no (?:stops|connections|layovers)|"
    r"without (?:stops|connections|layovers)|(?:no|do not include) connecting flights?)\b",
    re.IGNORECASE,
)
FLIGHT_REQUEST = re.compile(
    r"\b(?:flights?|fares?|fly|flying)\b.*\b(?:from|between|to)\b|"
    r"\bfrom\s+[^\n.!?]+?\s+to\s+[^\n.!?]+|"
    r"^\s*(?:find|search(?: for)?|show(?: me)?|list|look for)\b[^\n.!?]{0,72}\b(?:flights?|fares?)\b|"
    r"\b(?:a different|another|a new)\s+(?:departure\s+)?(?:day|date)\b",
    re.IGNORECASE,
)
SAME_DATE = re.compile(r"\b(?:same (?:date|day)|keep (?:the )?(?:existing |original )?date)\b", re.IGNORECASE)

MONTHS = {name.lower(): number for number, name in enumerate(month_name) if name}
MONTHS.update({name[:3]: number for name, number in MONTHS.items()})
MONTHS["sept"] = 9
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
ORDINAL = r"(?:st|nd|rd|th)?"
DATE_TEXT = re.compile(
    rf"(?<!\w)(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})(?!\w)|"
    rf"(?<!\w)(?P<day_first>\d{{1,2}}){ORDINAL}\s+(?P<month_second>{MONTH})\.?[, ]+"
    rf"(?P<year_last>\d{{4}})(?!\w)|"
    rf"(?<!\w)(?P<month_first>{MONTH})\.?\s+(?P<day_second>\d{{1,2}}){ORDINAL}[, ]+"
    rf"(?P<year_after>\d{{4}})(?!\w)|"
    r"\b(?P<relative>the day after tomorrow|day after tomorrow|tomorrow|today)\b",
    re.IGNORECASE,
)
EXCLUDED_DATE = re.compile(r"\b(?:not|except|excluding|instead of)\s+(?:on\s+)?$", re.IGNORECASE)


def requested_departure_dates(message: str) -> set[str]:
    """Resolve dates explicitly supplied by the traveler, independently of Gemini."""
    found = set()
    today = datetime.now(timezone.utc).date()
    for match in DATE_TEXT.finditer(message):
        if EXCLUDED_DATE.search(message[max(0, match.start() - 25):match.start()]):
            continue
        try:
            if match["iso"]:
                departure = date.fromisoformat(match["iso"])
            elif match["relative"]:
                relative = match["relative"].lower()
                days = {"today": 0, "tomorrow": 1}.get(relative, 2)
                departure = today + timedelta(days=days)
            else:
                month = match["month_first"] or match["month_second"]
                day = match["day_first"] or match["day_second"]
                year = match["year_last"] or match["year_after"]
                departure = date(int(year), MONTHS[month.lower()], int(day))
        except ValueError:
            continue
        found.add(departure.isoformat())
    return found
