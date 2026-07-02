from decimal import Decimal
from uuid import UUID


def row_to_dict(row) -> dict | None:
    if row is None:
        return None
    data = dict(row)
    return normalize(data)


def rows_to_list(rows) -> list[dict]:
    return [normalize(dict(row)) for row in rows]


def normalize(value):
    if isinstance(value, dict):
        return {key: normalize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize(item) for item in value]
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    return value
