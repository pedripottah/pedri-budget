"""Tests for strict integer VND parsing and formatting."""

from __future__ import annotations

import pytest

from pedri.core.models import format_vnd, format_vnd_compact, parse_vnd


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (45000, 45000),
        (0, 0),
        ("0", 0),
        ("45k", 45000),
        ("45K", 45000),
        ("45 k", 45000),
        ("1.5m", 1500000),
        ("1.5M", 1500000),
        ("2.25m", 2250000),
        ("2b", 2_000_000_000),
        ("1.5B", 1_500_000_000),
        ("45,000", 45000),
        ("1,250,000", 1_250_000),
        ("250000", 250000),
        ("250_000", 250000),
        ("45,000 ₫", 45000),
        ("100k VND", 100000),
        ("50k đ", 50000),
        (" 12.5k ", 12500),
    ],
)
def test_parse_vnd_valid(raw: str | int, expected: int) -> None:
    result = parse_vnd(raw)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "raw",
    [
        True,
        False,
        1.5,
        -100,
        "-45k",
        "+45k",
        "",
        "   ",
        "₫",
        "1.5",
        "1.2345k",
        "45,00",
        "45,0000",
        "1,,000",
        "45__000",
        "abc",
        "45x",
    ],
)
def test_parse_vnd_invalid(raw: object) -> None:
    with pytest.raises(ValueError):
        parse_vnd(raw)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, "0 ₫"),
        (45000, "45,000 ₫"),
        (1500000, "1,500,000 ₫"),
        (-45000, "-45,000 ₫"),
    ],
)
def test_format_vnd(amount: int, expected: str) -> None:
    assert format_vnd(amount) == expected


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, "0"),
        (500, "500"),
        (45000, "45k"),
        (45500, "45.5k"),
        (1000000, "1M"),
        (1500000, "1.5M"),
        (1500000000, "1.5B"),
        (-250000, "-250k"),
    ],
)
def test_format_vnd_compact(amount: int, expected: str) -> None:
    assert format_vnd_compact(amount) == expected


def test_formatters_reject_non_int() -> None:
    with pytest.raises(TypeError):
        format_vnd(10.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        format_vnd(True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        format_vnd_compact(1.5)  # type: ignore[arg-type]
