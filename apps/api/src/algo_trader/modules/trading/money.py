"""Money is integer paise (CLAUDE.md). Market prices stay float rupees until they become paise."""


def to_paise(rupees: float) -> int:
    """A market price in rupees as paise: 1253.5999755859375 is 125360."""
    return round(rupees * 100)


def _group(whole: str) -> str:
    """Indian digit grouping: 4523000 is 45,23,000."""
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    pairs: list[str] = []
    while len(head) > 2:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head, *pairs, tail])


def inr_paise(p: int) -> str:
    """₹4,52,300.00 for 45230000 paise; a loss is −₹15.34."""
    sign = "−" if p < 0 else ""
    whole, paise = divmod(abs(p), 100)
    return f"{sign}₹{_group(str(whole))}.{paise:02d}"
