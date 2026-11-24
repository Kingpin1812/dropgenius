"""Parse a supplier-offer CSV into validated OfferCreate objects (no I/O, no DB).

Rules:
- UTF-8, optional BOM, a header row (column names are case- and space-insensitive).
- Empty cells mean "unknown". Cells are text: nothing is evaluated (a cell starting
  with "=" is kept as plain text).
- `row` in errors is the spreadsheet row number (header = row 1); 0 = whole file.
- Error messages are fixed per field and never repeat the cell's contents.
"""

import csv
import io
from typing import Any

from pydantic import ValidationError

from app.schemas.offers import OfferCreate, RowError

MAX_ROWS = 200
EXTRA_CELLS = "More cells than columns. Check for commas inside numbers or text."
REQUIRED = ("supplier_name", "product_match")
SUPPLIER_COLUMNS = {
    "supplier_name": "name",
    "supplier_website": "website",
    "supplier_country": "country",
}
OFFER_COLUMNS = (
    "product_match",
    "unit_price",
    "currency",
    "moq",
    "shipping_cost",
    "shipping_destination",
    "delivery_min_days",
    "delivery_max_days",
    "return_policy",
    "rating",
    "rating_count",
    "source_url",
    "quoted_at",
    "expires_at",
    "notes",
)
KNOWN = set(SUPPLIER_COLUMNS) | set(OFFER_COLUMNS)

_NUMBER = "Use a plain number like 1299.50"
_WHOLE = "Use a whole number like 10"
_DAYS = "Use a whole number of days from 0 to 365"
_DATE = "Use a date like 2026-11-23"
_URL = "Use a full web address starting with https://"
_COUNTRY = "Use a 2-letter country code like IN"
FIELD_MESSAGES = {
    "supplier_name": "Required, up to 200 characters",
    "supplier_website": _URL,
    "supplier_country": _COUNTRY,
    "product_match": "Required, 3 to 300 characters",
    "unit_price": _NUMBER,
    "shipping_cost": _NUMBER,
    "currency": "Use a 3-letter currency code like INR",
    "moq": "Use a whole number of at least 1",
    "rating": "Use a number from 0 to 5 like 4.5",
    "rating_count": _WHOLE,
    "delivery_min_days": _DAYS,
    "delivery_max_days": _DAYS,
    "shipping_destination": _COUNTRY,
    "return_policy": "At most 500 characters",
    "notes": "At most 1000 characters",
    "source_url": _URL,
    "quoted_at": _DATE,
    "expires_at": _DATE,
}
# Row-level rules raised by OfferCreate's model validator (their text is fixed too).
RULE_MESSAGES = {
    "currency is required": "Give a currency when there is a price or shipping cost",
    "delivery_min_days must not exceed": "Minimum delivery days must not be more than maximum",
    "expires_at must not be before": "The expiry date must not be before the quote date",
}


def _column_for(loc: tuple[int | str, ...]) -> str | None:
    """Map a pydantic error location back to the CSV column name."""
    if not loc:
        return None
    if loc[0] == "supplier" and len(loc) > 1:
        reverse = {v: k for k, v in SUPPLIER_COLUMNS.items()}
        return reverse.get(str(loc[1]))
    return str(loc[0])


def _row_errors(row: int, exc: ValidationError) -> list[RowError]:
    errors: list[RowError] = []
    for err in exc.errors(include_input=False):
        column = _column_for(tuple(err["loc"]))
        if column is not None and column in FIELD_MESSAGES:
            message = FIELD_MESSAGES[column]
        else:
            message = next(
                (text for key, text in RULE_MESSAGES.items() if key in str(err["msg"])),
                "This row is not valid",
            )
            column = None
        error = RowError(row=row, field=column, message=message)
        if error not in errors:
            errors.append(error)
    return errors


def parse_offer_csv(text: str) -> tuple[list[OfferCreate], list[RowError]]:
    """All rows or none: when any error is returned, the offers list is empty."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿"), newline=""))
    try:
        header = reader.fieldnames
    except csv.Error:
        return [], [RowError(row=0, field=None, message="Could not read the file as CSV")]
    if not header:
        return [], [RowError(row=0, field=None, message="The file has no header row")]
    columns = [(name or "").strip().lower() for name in header]
    reader.fieldnames = columns

    errors: list[RowError] = []
    seen: set[str] = set()
    for name in columns:
        if name and name in seen:
            errors.append(RowError(row=0, field=name, message="Duplicate column"))
        seen.add(name)
    for name in columns:
        if name and name not in KNOWN:
            errors.append(RowError(row=0, field=name, message="Unknown column"))
    for name in REQUIRED:
        if name not in columns:
            errors.append(RowError(row=0, field=name, message="Missing column"))
    if errors:
        return [], errors

    offers: list[OfferCreate] = []
    data_rows = 0
    try:
        for record in reader:
            cells = {k: (v or "").strip() for k, v in record.items() if k and isinstance(v, str)}
            # Cells beyond the header land under the key None. They usually mean an
            # unquoted comma (e.g. 1,299.50 split into "1" and "299.50"): never guess.
            extra = [c for c in (record.get(None) or []) if isinstance(c, str) and c.strip()]
            if not any(cells.values()) and not extra:
                continue  # blank line
            data_rows += 1
            if data_rows > MAX_ROWS:
                return [], [RowError(row=0, field=None, message="At most 200 rows per import")]
            if extra:
                errors.append(RowError(row=reader.line_num, field=None, message=EXTRA_CELLS))
                continue
            payload: dict[str, Any] = {
                "supplier": {
                    field: cells[col] for col, field in SUPPLIER_COLUMNS.items() if cells.get(col)
                },
                **{col: cells[col] for col in OFFER_COLUMNS if cells.get(col)},
            }
            try:
                offers.append(OfferCreate.model_validate(payload))
            except ValidationError as exc:
                errors.extend(_row_errors(reader.line_num, exc))
    except csv.Error:
        return [], [RowError(row=0, field=None, message="Could not read the file as CSV")]

    return ([], errors) if errors else (offers, [])
