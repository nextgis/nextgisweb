import re

import pytest

from nextgisweb.core.exception import ValidationError

from ..where_sql import (
    FunctionNotAllowedError,
    OperatorNotAllowedError,
    WhereSyntaxError,
    WhereUnsupportedError,
    WhereValidationError,
    _validate_where_lru_cache,
    validate_where_cached,
    validate_where_expression,
)


@pytest.mark.parametrize(
    "expression, functions",
    (
        pytest.param("age > 30", (), id="comparison"),
        pytest.param('"Mixed Case" = 1 AND "src.name" = 2', (), id="quoted-identifiers"),
        pytest.param("age > 30 AND lower(name) = 'alice'", ("lower",), id="and"),
        pytest.param("a = 1 OR b = 2", (), id="or"),
        pytest.param("NOT (a = 1 OR b < 2)", (), id="not"),
        pytest.param("f OPERATOR(pg_catalog.=) 1", (), id="qualified-operator"),
        pytest.param("CASE WHEN a THEN 1 ELSE 2 END = 1", (), id="case"),
        pytest.param("age BETWEEN 1 AND 5", (), id="between"),
        pytest.param("name NOT BETWEEN 'a' AND 'b'", (), id="not-between"),
        pytest.param("id IN (1, 2)", (), id="in-two-values"),
        pytest.param("name LIKE 'A%'", (), id="like-uppercase"),
        pytest.param("name LIKE 'x%'", (), id="like"),
        pytest.param("name ILIKE 'a%'", (), id="ilike-lowercase"),
        pytest.param("name ILIKE 'x%'", (), id="ilike"),
        pytest.param("name LIKE 'x!%' ESCAPE '!'", ("like_escape",), id="like-escape"),
        pytest.param("name ILIKE 'x!%' ESCAPE '!'", ("like_escape",), id="ilike-escape"),
        pytest.param("a IS NULL AND b IS NOT NULL", (), id="is-null"),
        pytest.param("a IS TRUE AND b IS NOT FALSE", (), id="is"),
        pytest.param("a IS UNKNOWN AND b IS NOT UNKNOWN", (), id="is-unknown"),
        pytest.param("a IS DISTINCT FROM b", (), id="is-distinct"),
        pytest.param("name = 'value -- not a comment'", (), id="string-line-comment"),
        pytest.param("name = 'value /* not a comment */'", (), id="string-block-comment"),
        pytest.param("name = E'it\\'s'", (), id="escape-string"),
        pytest.param("name = $$a\\b$$", (), id="dollar-quoted-string"),
        pytest.param("';' = ';'", (), id="string-semicolon"),
        pytest.param("\"░\" = '░'", (), id="unicode-column-and-scalar"),
        pytest.param("DATE '2020-01-01' < created_at", (), id="date-literal"),
        pytest.param("name::text = 'alice'", (), id="cast-text"),
        pytest.param("a::integer = 1", (), id="cast-integer"),
        pytest.param("a::varchar(10) = 'x'", (), id="cast-varchar"),
        pytest.param("a::numeric(10, 2) > 1", (), id="cast-numeric"),
        pytest.param("a::double precision > 1", (), id="cast-double-precision"),
        pytest.param("a::pg_catalog.text = 'x'", (), id="cast-catalog-text"),
        pytest.param("data::jsonb = '{}'::jsonb", (), id="cast-jsonb"),
        pytest.param("CAST(a AS text) = 'x'", (), id="cast-expression"),
        pytest.param("CURRENT_DATE > created_at", ("current_date",), id="current-date"),
        pytest.param("coalesce(name, '') = ''", ("coalesce",), id="coalesce"),
        pytest.param("greatest(a, b) > 0", ("greatest",), id="greatest"),
        pytest.param("least(a, b) > 0", ("least",), id="least"),
        pytest.param("NULLIF(a, 1) = 2", ("nullif",), id="nullif"),
        pytest.param("lower(n) = 'a' AND upper(c) = 'N'", ("lower", "upper"), id="upper-lower"),
        pytest.param("\"LOWER\"(name) = 'alice'", ("lower",), id="quoted-function"),
        pytest.param("trim(name) = 'x'", ("btrim",), id="trim"),
        pytest.param("trim(LEADING 'x' FROM name) = 'y'", ("ltrim",), id="trim-leading"),
        pytest.param("substring(name FROM 1 FOR 2) = 'ab'", ("substring",), id="substring"),
        pytest.param("extract(year FROM created_at) = 2020", ("extract",), id="extract"),
        pytest.param("position('a' IN name) > 0", ("position",), id="position"),
        pytest.param("overlay(name PLACING 'x' FROM 1) = 'x'", ("overlay",), id="overlay"),
        pytest.param("created_at AT TIME ZONE 'UTC' > now()", ("now", "timezone"), id="timezone"),
    ),
)
def test_valid(expression, functions):
    validated = validate_where_expression(expression)
    assert validated.expression == expression
    assert validated.functions == functions


def test_custom_function():
    with pytest.raises(ValidationError, match=re.escape("Function 'my_func' is not allowed")):
        validate_where_expression("my_func(a) = 1")

    validated = validate_where_expression("my_func(a) = 1", extra_functions=("my_func",))

    assert validated.expression == "my_func(a) = 1"
    assert validated.functions == ("my_func",)


def test_custom_operator():
    with pytest.raises(ValidationError, match=re.escape("Operator '~' is not allowed")):
        validate_where_expression("a ~ 'x.*'")

    validated = validate_where_expression("a ~ 'x.*'", extra_operators=("~",))
    assert validated.operators == ("~",)

    validated = validate_where_expression("a !~* 'x'", extra_operators=("!~*",))
    assert validated.operators == ("!~*",)


def assert_invalid(expression, exc_type, exc_msg, expected_offset):
    with pytest.raises(exc_type, match=re.escape(exc_msg)) as exc:
        validate_where_expression(expression)
    assert exc.type is exc_type

    exc_offset = exc.value.data.get("offset", -1)
    assert exc_offset == expected_offset


@pytest.mark.parametrize(
    "expression, exc_msg, expected_offset",
    (
        pytest.param("", "expression is empty", -1, id="empty"),
        pytest.param("  ", "expression is empty", -1, id="whitespace"),
        pytest.param("/*", "Invalid syntax", 0, id="unterminated-comment"),
        pytest.param("'unterminated", "Invalid syntax", 0, id="unterminated-string"),
        pytest.param("TRUE;", "Invalid syntax", 4, id="trailing-semicolon"),
        pytest.param("a = 1; DROP TABLE x", "Invalid syntax", 5, id="multiple-statements"),
        pytest.param("a = 1)", "Invalid syntax", 5, id="unmatched-parenthesis"),
        pytest.param("true) OR (true", "Invalid syntax", 4, id="parenthesis-or"),
        pytest.param("TRUE) AND (TRUE", "Invalid syntax", 4, id="parenthesis-and"),
        pytest.param("true) ORDER BY (1", "Invalid syntax", 4, id="parenthesis-order-by"),
        pytest.param("true) LIMIT (1", "Invalid syntax", 4, id="parenthesis-limit"),
        pytest.param("DISTINCT true", "Invalid syntax", -1, id="distinct"),
    ),
)
def test_invalid_syntax(expression, exc_msg, expected_offset):
    assert_invalid(expression, WhereSyntaxError, exc_msg, expected_offset)


@pytest.mark.parametrize(
    "expression, exc_msg, expected_offset",
    (
        pytest.param("$1 = ''", "Unsupported construct", 0, id="parameter"),
        pytest.param(" AND ".join(("TRUE",) * 1024), "is too long", -1, id="expression-too-long"),
        pytest.param("a = 1 -- comment", "Comments are not", 6, id="line-comment"),
        pytest.param("∞ = 1 -- comment", "Comments are not", 6, id="line-comment-unicode"),
        pytest.param("a = 1 /* comment */", "Comments are not", 6, id="block-comment"),
        pytest.param("a = 'x\\' AND b = 'y'", "Backslashes are", 4, id="string-backslash"),
        pytest.param("a = N'x\\'", "Backslashes are", 5, id="national-string-backslash"),
        pytest.param("a = U&'d\\0061t'", "Backslashes are", 4, id="unicode-string-backslash"),
        pytest.param("count(*) > 1", "Aggregate", 0, id="agg-count"),
        pytest.param("lower(a ORDER BY b) = 'x'", "Aggregate", 0, id="agg-order"),
        pytest.param("lower(a) FILTER (WHERE 1 = 1) = 'x'", "Aggregate", 0, id="agg-filter"),
        pytest.param("concat(VARIADIC a) = 'x'", "Unsupported construct", 0, id="variadic"),
        pytest.param("a::regclass IS NOT NULL", "Type 'regclass' is not", 3, id="regclass"),
        pytest.param("a::public.foo IS NOT NULL", "Type 'public.foo' is not", 3, id="qtype"),
        pytest.param("a::int[] IS NOT NULL", "Unsupported construct", 3, id="array-type"),
        pytest.param("a SIMILAR TO 'x'", "Unsupported operator", 2, id="similar-to"),
        pytest.param("a = ANY(ARRAY[1, 2])", "Unsupported operator", 2, id="any-array"),
        pytest.param("EXISTS (SELECT 1)", "Unsupported construct", 0, id="exists-subquery"),
        pytest.param("id IN (SELECT 1)", "Unsupported construct", 3, id="in-subquery"),
        pytest.param("a = (SELECT 1)", "Unsupported construct", 4, id="scalar-subquery"),
    ),
)
def test_unsupported(expression, exc_msg, expected_offset):
    assert_invalid(expression, WhereUnsupportedError, exc_msg, expected_offset)


@pytest.mark.parametrize(
    "expression, exc_msg, expected_offset",
    (
        pytest.param("unknown(a) = 1", "Function 'unknown' is not", 0, id="unknown"),
        pytest.param("  foo() = 1  ", "Function 'foo' is not", 2, id="with-whitespace"),
        pytest.param("normalize(a) = 'x'", "Function 'normalize' is not", 0, id="normalize"),
    ),
)
def test_function_not_allowed(expression, exc_msg, expected_offset):
    assert_invalid(expression, FunctionNotAllowedError, exc_msg, expected_offset)


@pytest.mark.parametrize(
    "expression, exc_msg, expected_offset",
    (
        pytest.param("a ~ 'x.*'", "Operator '~' is not", 2, id="regex"),
        pytest.param("a ~* 'x.*'", "Operator '~*' is not", 2, id="regex-case-insensitive"),
        pytest.param("a !~ 'x.*'", "Operator '!~' is not", 2, id="regex-negated"),
    ),
)
def test_opeation_not_allowed(expression, exc_msg, expected_offset):
    assert_invalid(expression, OperatorNotAllowedError, exc_msg, expected_offset)


@pytest.mark.parametrize(
    "expression",
    (
        pytest.param("*", id="asterisk"),
        pytest.param("tab.id > 30", id="unquoted"),
        pytest.param('"src".id > 30', id="quoted"),
        pytest.param("a.b.c > 30", id="multiple"),
        pytest.param("src.* = 1", id="wildcard"),
    ),
)
def test_qualified_column(expression):
    assert_invalid(expression, WhereValidationError, "must be unqualified", 0)


def test_unicode_offset():
    expression = "\"{0}\" = '{0}' ("
    try:
        validate_where_expression(expression.format("a"))
    except WhereSyntaxError as e:
        offset_ascii = e.data["offset"]
        assert offset_ascii > 0
    else:
        assert False

    try:
        validate_where_expression(expression.format("░"))
    except WhereSyntaxError as e:
        offset_unicode = e.data["offset"]
        assert offset_unicode > 0
    else:
        assert False

    assert offset_ascii == offset_unicode


def test_cached_validation():
    _validate_where_lru_cache.cache_clear()
    expression = "a = 1"

    first = validate_where_cached(expression)
    second = validate_where_cached(expression)
    assert first is second
    assert _validate_where_lru_cache.cache_info().hits >= 1

    # A different allowlist must not reuse the cached result.
    with_extra_function = validate_where_cached(expression, extra_functions=("my_func",))
    assert with_extra_function is not first

    # A cached failure must not hide a name that has since been allowed.
    with pytest.raises(ValidationError, match="Function 'my_func' is not allowed"):
        validate_where_cached("my_func(a) = 1")
    allowed = validate_where_cached("my_func(a) = 1", extra_functions=("my_func",))
    assert allowed.functions == ("my_func",)

    # The expression itself is part of the cache key as well.
    other = validate_where_cached("b = 1")
    assert other is not first
