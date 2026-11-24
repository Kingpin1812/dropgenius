from decimal import Decimal

from app.suppliers.csv_import import MAX_ROWS, parse_offer_csv

HEADER = "supplier_name,product_match,unit_price,currency,shipping_cost,moq"


def test_parses_bom_crlf_and_blank_lines() -> None:
    text = "﻿" + HEADER + "\r\nFan Factory,USB neck fan,120.50,INR,20.00,10\r\n\r\n,,,,,\r\n"
    offers, errors = parse_offer_csv(text)
    assert errors == []
    [offer] = offers
    assert offer.supplier is not None and offer.supplier.name == "Fan Factory"
    assert (offer.unit_price, offer.currency, offer.shipping_cost, offer.moq) == (
        Decimal("120.50"),
        "INR",
        Decimal("20.00"),
        10,
    )


def test_empty_cells_stay_unknown() -> None:
    offers, errors = parse_offer_csv(HEADER + "\nFan Factory,USB neck fan,,,,\n")
    assert errors == []
    assert offers[0].unit_price is None and offers[0].moq is None


def test_headers_are_case_and_space_insensitive() -> None:
    offers, errors = parse_offer_csv(" Supplier_Name , PRODUCT_MATCH \nFan Factory,USB fan\n")
    assert errors == [] and len(offers) == 1


def test_required_columns_and_unknown_column_errors() -> None:
    _, errors = parse_offer_csv("supplier_name,price_guess\nFan Factory,10\n")
    found = {(e.row, e.field, e.message) for e in errors}
    assert (0, "product_match", "Missing column") in found
    assert (0, "price_guess", "Unknown column") in found


def test_bad_cells_report_row_and_field_without_echoing_value() -> None:
    text = (
        HEADER
        + '\nFan Factory,USB neck fan,"1,299.50",INR,,\n'
        + "Fan Factory,USB neck fan,10.00,rupees,,\n"
    )
    offers, errors = parse_offer_csv(text)
    assert offers == []
    by_row = {(e.row, e.field): e.message for e in errors}
    assert by_row[(2, "unit_price")] == "Use a plain number like 1299.50"
    assert by_row[(3, "currency")] == "Use a 3-letter currency code like INR"
    joined = " ".join(e.message for e in errors)
    assert "1,299.50" not in joined and "rupees" not in joined


def test_row_level_rule_errors_have_fixed_text() -> None:
    _, errors = parse_offer_csv(HEADER + "\nFan Factory,USB neck fan,10.00,,,\n")
    assert [(e.row, e.message) for e in errors] == [
        (2, "Give a currency when there is a price or shipping cost")
    ]


def test_formula_like_text_is_kept_as_plain_text() -> None:
    formula = '=HYPERLINK("http://evil.example.com","click")'
    text = 'supplier_name,product_match\nFan Factory,"' + formula.replace('"', '""') + '"\n'
    offers, errors = parse_offer_csv(text)
    assert errors == []
    assert offers[0].product_match == formula


def test_oversized_cell_is_a_field_error() -> None:
    _, errors = parse_offer_csv("supplier_name,product_match\nFan Factory," + "x" * 10_000 + "\n")
    assert [(e.row, e.field) for e in errors] == [(2, "product_match")]
    assert "x" * 50 not in errors[0].message


def test_more_than_200_rows_refused() -> None:
    rows = "\n".join(f"Supplier {i},Product {i}" for i in range(MAX_ROWS + 1))
    offers, errors = parse_offer_csv("supplier_name,product_match\n" + rows + "\n")
    assert MAX_ROWS == 200
    assert offers == []
    assert [(e.row, e.message) for e in errors] == [(0, "At most 200 rows per import")]


def test_empty_file_is_an_error() -> None:
    _, errors = parse_offer_csv("")
    assert [(e.row, e.message) for e in errors] == [(0, "The file has no header row")]


# --- final review fixes ---------------------------------------------------------------


def test_extra_cells_beyond_the_header_are_a_row_error() -> None:
    # Review I-1: an unquoted "1,299.50" in the last column became price 1.00, silently.
    text = "supplier_name,product_match,currency,unit_price\nAcme,Widget A,USD,1,299.50\n"
    offers, errors = parse_offer_csv(text)
    assert offers == []
    assert [(e.row, e.field, e.message) for e in errors] == [
        (2, None, "More cells than columns. Check for commas inside numbers or text.")
    ]
    assert "299" not in errors[0].message


def test_duplicate_columns_refused() -> None:
    # Review M-1 (graded up): with two unit_price columns the last one silently won.
    _, errors = parse_offer_csv("supplier_name,product_match,unit_price,Unit_Price\nA,B,1,999\n")
    assert [(e.row, e.field, e.message) for e in errors] == [(0, "unit_price", "Duplicate column")]
