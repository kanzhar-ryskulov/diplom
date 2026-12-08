"""Small request value parsers used by list and filter endpoints."""


def parse_positive_pk(value):
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed <= 0 or parsed > 9_223_372_036_854_775_807:
        return None
    return parsed
