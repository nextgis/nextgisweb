import re
from collections.abc import Callable, Iterable, Iterator
from functools import lru_cache
from typing import NamedTuple

from msgspec import Struct, field
from pglast import Error as PgError
from pglast import ast, enums, parse_sql, scan

from nextgisweb.env import gettext, gettextf

from nextgisweb.core.exception import ValidationError

MAX_WHERE_LENGTH = 4096
WHERE_VALIDATION_CACHE_SIZE = 256

WHERE_FUNCTION_NAME_RE = re.compile(r"[a-z_][a-z0-9_]*")
WHERE_OPERATOR_NAME_RE = re.compile(r"[~!@#$%^&*+=`<>?|/-]+")


class WhereAllowlist(Struct, kw_only=True, forbid_unknown_fields=True):
    """Names allowed in addition to the built-in defaults."""

    functions: list[str] | None = field(default_factory=list)
    operators: list[str] | None = field(default_factory=list)


class ValidatedWhere(NamedTuple):
    expression: str
    functions: tuple[str, ...]
    operators: tuple[str, ...]


DEFAULT_WHERE_FUNCTIONS = frozenset(
    (
        "abs",
        "age",
        "array_length",
        "btrim",
        "ceil",
        "ceiling",
        "char_length",
        "coalesce",
        "concat",
        "concat_ws",
        "current_catalog",
        "current_date",
        "current_role",
        "current_schema",
        "current_time",
        "current_timestamp",
        "current_user",
        "date_part",
        "date_trunc",
        "extract",
        "floor",
        "greatest",
        "initcap",
        "jsonb_extract_path",
        "jsonb_extract_path_text",
        "jsonb_typeof",
        "least",
        "left",
        "length",
        "localtime",
        "localtimestamp",
        "lower",
        "lpad",
        "ltrim",
        "md5",
        "now",
        "nullif",
        "octet_length",
        "overlay",
        "position",
        "power",
        "repeat",
        "replace",
        "reverse",
        "right",
        "round",
        "rpad",
        "rtrim",
        "session_user",
        "split_part",
        "sqrt",
        "strpos",
        "substr",
        "substring",
        "timezone",
        "to_char",
        "to_date",
        "to_number",
        "to_timestamp",
        "translate",
        "trim",
        "trunc",
        "upper",
        "user",
    )
)

# Some SQL functions have dedicated AST nodes instead of FuncCall. Map them to
# their SQL names so they are checked against the same function allowlist.
_MINMAX_FUNCTION_NAMES = {
    enums.MinMaxOp.IS_GREATEST: "greatest",
    enums.MinMaxOp.IS_LEAST: "least",
}

_SQL_VALUE_FUNCTION_NAMES = {
    enums.SQLValueFunctionOp.SVFOP_CURRENT_DATE: "current_date",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_TIME: "current_time",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_TIME_N: "current_time",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_TIMESTAMP: "current_timestamp",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_TIMESTAMP_N: "current_timestamp",
    enums.SQLValueFunctionOp.SVFOP_LOCALTIME: "localtime",
    enums.SQLValueFunctionOp.SVFOP_LOCALTIME_N: "localtime",
    enums.SQLValueFunctionOp.SVFOP_LOCALTIMESTAMP: "localtimestamp",
    enums.SQLValueFunctionOp.SVFOP_LOCALTIMESTAMP_N: "localtimestamp",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_ROLE: "current_role",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_USER: "current_user",
    enums.SQLValueFunctionOp.SVFOP_USER: "user",
    enums.SQLValueFunctionOp.SVFOP_SESSION_USER: "session_user",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_CATALOG: "current_catalog",
    enums.SQLValueFunctionOp.SVFOP_CURRENT_SCHEMA: "current_schema",
}

# SQL syntax like TRIM(...) or EXTRACT(... FROM ...) is parsed into pg_catalog
# calls with COERCE_SQL_SYNTAX, checked under the unqualified name.
_SQL_SYNTAX_FUNCTION_NAMES = {
    "btrim": "trim",
    "ltrim": "trim",
    "rtrim": "trim",
}

# LIKE ... ESCAPE ... adds a like_escape() call, allowed only there
_LIKE_ESCAPE_FUNCTION = ("pg_catalog", "like_escape")
_LIKE_EXPR_KINDS = frozenset((enums.A_Expr_Kind.AEXPR_LIKE, enums.A_Expr_Kind.AEXPR_ILIKE))

DEFAULT_WHERE_OPERATORS = frozenset(
    (
        "=",
        "<>",
        "!=",
        "<",
        ">",
        "<=",
        ">=",
        "+",
        "-",
        "*",
        "/",
        "%",
        "^",
        "||",
    )
)

# Expression kinds like IN, LIKE and BETWEEN are grammar, not extensible
# operators, so they are always allowed. NULLIF is an exception: it is a
# function and is checked against the function allowlist in _validate_node().
_ALLOWED_EXPR_KINDS = frozenset(
    (
        enums.A_Expr_Kind.AEXPR_OP,
        enums.A_Expr_Kind.AEXPR_IN,
        enums.A_Expr_Kind.AEXPR_LIKE,
        enums.A_Expr_Kind.AEXPR_ILIKE,
        enums.A_Expr_Kind.AEXPR_BETWEEN,
        enums.A_Expr_Kind.AEXPR_NOT_BETWEEN,
        enums.A_Expr_Kind.AEXPR_BETWEEN_SYM,
        enums.A_Expr_Kind.AEXPR_NOT_BETWEEN_SYM,
        enums.A_Expr_Kind.AEXPR_DISTINCT,
        enums.A_Expr_Kind.AEXPR_NOT_DISTINCT,
        enums.A_Expr_Kind.AEXPR_NULLIF,
    )
)

# Grammar constructs (CASE, casts, IS NULL / IS TRUE, AND / OR / NOT) are
# sanctioned syntax rather than functions or operators: they carry no callable
# name to allowlist and are therefore always allowed. The remaining nodes are
# checked in _validate_node() against the function or operator allowlists.
# Attributes not listed here must be empty, so unknown constructs are rejected.
_NODE_ATTRS: dict[type[ast.Node], frozenset[str]] = {
    node_type: frozenset(attrs)
    for node_type, attrs in (
        (ast.A_Const, ("isnull", "val")),
        (
            ast.A_Expr,
            ("kind", "name", "lexpr", "rexpr", "rexpr_list_start", "rexpr_list_end", "location"),
        ),
        (ast.Boolean, ("boolval",)),
        (ast.BooleanTest, ("arg", "booltesttype", "location")),
        (ast.BoolExpr, ("boolop", "args", "location")),
        (ast.CaseExpr, ("arg", "args", "defresult", "location")),
        (ast.CaseWhen, ("expr", "result", "location")),
        (ast.CoalesceExpr, ("args", "location")),
        (ast.ColumnRef, ("fields", "location")),
        (ast.Float, ("fval",)),
        (ast.FuncCall, ("funcname", "args", "funcformat", "location")),
        (ast.Integer, ("ival",)),
        (ast.MinMaxExpr, ("op", "args", "location")),
        (ast.NullTest, ("arg", "nulltesttype", "location")),
        (ast.SQLValueFunction, ("op", "typmod", "location")),
        (ast.String, ("sval",)),
        (ast.TypeCast, ("arg", "typeName", "location")),
        # No setof, pct_type (%TYPE) or arrayBounds (arrays)
        (ast.TypeName, ("names", "typmods", "typemod", "location")),
    )
}

# Types allowed in casts. Casts call type input functions, so arbitrary types
# could bypass the function allowlist.
_ALLOWED_TYPES = frozenset(
    (
        "bool",
        "bpchar",
        "date",
        "float4",
        "float8",
        "int2",
        "int4",
        "int8",
        "interval",
        "json",
        "jsonb",
        "numeric",
        "text",
        "time",
        "timestamp",
        "timestamptz",
        "timetz",
        "uuid",
        "varchar",
    )
)

# Only these SelectStmt fields may carry meaningful values for our wrapped query.
# Any other field must remain empty/default; this is safer than a blacklist when
# pglast adds new statement fields.
_STMT_ALLOWED_NONEMPTY_FIELDS = frozenset(
    {
        "all",
        "fromClause",
        "groupDistinct",
        "limitOption",
        "op",
        "targetList",
        "whereClause",
    }
)

_COMMENT_TOKENS = frozenset(("SQL_COMMENT", "C_COMMENT"))

_STRING_TOKENS = frozenset(("SCONST", "USCONST", "BCONST", "XCONST"))

_PARSE_PREFIX = "SELECT 1 FROM src WHERE TRUE AND ("

type _Template = Callable[..., object]


def _error(message: object) -> ValidationError:
    return ValidationError(message=message)


def _error_at(
    offset: int | None,
    with_position: _Template,
    without_position: _Template,
    *args,
) -> ValidationError:
    """Build a validation error with a zero-based offset into the expression"""
    if offset is None:
        return ValidationError(message=without_position(*args))
    return ValidationError(message=with_position(*args, offset + 1), data={"offset": offset})


def _expr_offset(location: int | None, *, prefix_len: int = 0) -> int | None:
    if location is None:
        return None
    value = location - prefix_len
    return value if value >= 0 else None


def _node_offset(node: ast.Node) -> int | None:
    return _expr_offset(getattr(node, "location", None), prefix_len=len(_PARSE_PREFIX))


def _pg_error_offset(exc: PgError, query: str, *, prefix_len: int = 0) -> int | None:
    # pglast treats the parser's character position as a byte offset, undo it
    index = exc.args[1] if len(exc.args) > 1 else None
    if not isinstance(index, int):
        return None
    position = len(query[:index].encode("utf-8"))
    return _expr_offset(min(position, len(query)), prefix_len=prefix_len)


def _is_empty(value) -> bool:
    return value is None or value is False or value == [] or value == ()


def _walk(node) -> Iterator[ast.Node]:
    if isinstance(node, ast.Node):
        yield node
        for name in node:
            yield from _walk(getattr(node, name, None))
    elif isinstance(node, (tuple, list)):
        for item in node:
            yield from _walk(item)


def _check_function(
    name: str | None,
    allowed_functions: frozenset[str],
    used_functions: set[str],
    offset: int | None = None,
):
    if name is None or name not in allowed_functions:
        raise _error_at(
            offset,
            gettextf("Function '{}' is not allowed in the WHERE expression (position {})."),
            gettextf("Function '{}' is not allowed in the WHERE expression."),
            name or "UNKNOWN",
        )
    used_functions.add(name)


def _func_call_name(node: ast.FuncCall) -> tuple[str, ...]:
    return tuple(getattr(n, "sval", "?") for n in node.funcname or ())


def _validate_node(
    node: ast.Node,
    allowed_functions: frozenset[str],
    allowed_operators: frozenset[str],
    used_functions: set[str],
    used_operators: set[str],
    grammar_nodes: set[int],
):
    offset = _node_offset(node)

    allowed_attrs = _NODE_ATTRS.get(type(node))
    if allowed_attrs is None:
        raise _error_at(
            offset,
            gettextf("Unsupported construct in the WHERE expression (position {})."),
            gettextf("Unsupported construct in the WHERE expression."),
        )

    # Before the attribute check for a clearer message
    if isinstance(node, ast.FuncCall) and (
        node.agg_star
        or node.agg_distinct
        or node.agg_filter
        or node.over
        or node.agg_order
        or node.agg_within_group
    ):
        raise _error_at(
            offset,
            gettextf(
                "Aggregate and window functions are not allowed in the WHERE expression "
                "(position {})."
            ),
            gettextf("Aggregate and window functions are not allowed in the WHERE expression."),
        )

    for name in type(node).__slots__:
        if name not in allowed_attrs and not _is_empty(getattr(node, name, None)):
            raise _error_at(
                offset,
                gettextf("Unsupported construct in the WHERE expression (position {})."),
                gettextf("Unsupported construct in the WHERE expression."),
            )

    if isinstance(node, ast.A_Expr):
        kind = node.kind
        if kind not in _ALLOWED_EXPR_KINDS:
            raise _error_at(
                offset,
                gettextf("Unsupported operator in the WHERE expression (position {})."),
                gettextf("Unsupported operator in the WHERE expression."),
            )

        rexpr = node.rexpr
        if (
            kind in _LIKE_EXPR_KINDS
            and isinstance(rexpr, ast.FuncCall)
            and _func_call_name(rexpr) == _LIKE_ESCAPE_FUNCTION
        ):
            grammar_nodes.add(id(rexpr))

        if kind == enums.A_Expr_Kind.AEXPR_NULLIF:
            _check_function("nullif", allowed_functions, used_functions, offset)
        elif kind == enums.A_Expr_Kind.AEXPR_OP:
            name = node.name or ()
            if len(name) != 1:
                raise _error_at(
                    offset,
                    gettextf("Unsupported operator in the WHERE expression (position {})."),
                    gettextf("Unsupported operator in the WHERE expression."),
                )
            op = name[0].sval
            if op not in allowed_operators:
                raise _error_at(
                    offset,
                    gettextf(
                        "Operator '{}' is not allowed in the WHERE expression (position {})."
                    ),
                    gettextf("Operator '{}' is not allowed in the WHERE expression."),
                    op,
                )
            used_operators.add(op)

    elif isinstance(node, ast.ColumnRef):
        fields = node.fields or ()
        if (
            len(fields) != 2
            or not isinstance(fields[0], ast.String)
            or not isinstance(fields[1], ast.String)
            or fields[0].sval != "src"
        ):
            raise _error_at(
                offset,
                gettextf(
                    "Table columns in the WHERE expression must be prefixed with 'src.' "
                    "(position {})."
                ),
                gettextf("Table columns in the WHERE expression must be prefixed with 'src.'."),
            )

    elif isinstance(node, ast.FuncCall):
        if id(node) in grammar_nodes:
            return

        funcname = _func_call_name(node)

        if (
            len(funcname) == 2
            and funcname[0] == "pg_catalog"
            and node.funcformat == enums.CoercionForm.COERCE_SQL_SYNTAX
        ):
            name = _SQL_SYNTAX_FUNCTION_NAMES.get(funcname[1], funcname[1])
            _check_function(name, allowed_functions, used_functions, offset)
            return

        if len(funcname) != 1:
            raise _error_at(
                offset,
                gettextf("Function '{}' is not allowed in the WHERE expression (position {})."),
                gettextf("Function '{}' is not allowed in the WHERE expression."),
                ".".join(funcname),
            )
        _check_function(funcname[0], allowed_functions, used_functions, offset)

    elif isinstance(node, ast.TypeName):
        names = tuple(getattr(n, "sval", "?") for n in node.names or ())
        if len(names) == 2 and names[0] == "pg_catalog":
            names = names[1:]
        if len(names) != 1 or names[0] not in _ALLOWED_TYPES:
            raise _error_at(
                offset,
                gettextf("Type '{}' is not allowed in the WHERE expression (position {})."),
                gettextf("Type '{}' is not allowed in the WHERE expression."),
                ".".join(names),
            )

    elif isinstance(node, ast.CoalesceExpr):
        _check_function("coalesce", allowed_functions, used_functions, offset)

    elif isinstance(node, ast.MinMaxExpr):
        _check_function(
            _MINMAX_FUNCTION_NAMES.get(node.op), allowed_functions, used_functions, offset
        )

    elif isinstance(node, ast.SQLValueFunction):
        _check_function(
            _SQL_VALUE_FUNCTION_NAMES.get(node.op), allowed_functions, used_functions, offset
        )


def _check_tokens(expression: str, tokens) -> None:
    for token in tokens:
        if token.name in _COMMENT_TOKENS:
            raise _error_at(
                token.start,
                gettextf("Comments are not allowed in the WHERE expression (position {})."),
                gettextf("Comments are not allowed in the WHERE expression."),
            )

        # Backslashes depend on standard_conforming_strings except in E'...'
        # and dollar-quoted strings, and pglast always assumes it's on
        if token.name in _STRING_TOKENS:
            text = expression[token.start : token.end + 1]
            if "\\" in text and text[:1] not in ("E", "e", "$"):
                raise _error_at(
                    token.start,
                    gettextf(
                        "Backslashes are only allowed in E'...' strings in the WHERE "
                        "expression (position {})."
                    ),
                    gettextf(
                        "Backslashes are only allowed in E'...' strings in the WHERE expression."
                    ),
                )


def validate_where_expression(
    expression: str,
    allowed_functions: Iterable[str],
    allowed_operators: Iterable[str] = DEFAULT_WHERE_OPERATORS,
) -> ValidatedWhere:
    stripped = expression.strip()

    if not stripped:
        raise _error(gettext("WHERE expression is empty."))

    if len(stripped) > MAX_WHERE_LENGTH:
        raise _error(
            gettextf("WHERE expression is too long, maximum length is {} characters.")(
                MAX_WHERE_LENGTH
            )
        )

    try:
        tokens = scan(expression)
    except PgError as exc:
        raise _error_at(
            _pg_error_offset(exc, expression),
            gettextf("Invalid WHERE expression (position {})."),
            gettextf("Invalid WHERE expression."),
        ) from None

    _check_tokens(expression, tokens)

    query = f"{_PARSE_PREFIX}{expression})"
    try:
        parsed = parse_sql(query)
    except PgError as exc:
        raise _error_at(
            _pg_error_offset(exc, query, prefix_len=len(_PARSE_PREFIX)),
            gettextf("Invalid WHERE expression (position {})."),
            gettextf("Invalid WHERE expression."),
        ) from None

    single_expression_error = _error(gettext("Only a single WHERE expression is allowed."))

    if len(parsed) != 1:
        raise single_expression_error

    stmt = parsed[0].stmt
    if not isinstance(stmt, ast.SelectStmt) or stmt.op != enums.SetOperation.SETOP_NONE:
        raise single_expression_error

    target_list = stmt.targetList or ()
    if len(target_list) != 1 or not isinstance(target_list[0], ast.ResTarget):
        raise single_expression_error

    for name in stmt.__slots__:
        if name not in _STMT_ALLOWED_NONEMPTY_FIELDS and not _is_empty(getattr(stmt, name)):
            raise single_expression_error

    from_clause = stmt.fromClause or ()
    if (
        len(from_clause) != 1
        or not isinstance(from_clause[0], ast.RangeVar)
        or from_clause[0].schemaname is not None
        or from_clause[0].relname != "src"
    ):
        raise single_expression_error

    where = stmt.whereClause
    if not isinstance(where, ast.BoolExpr) or where.boolop != enums.BoolExprType.AND_EXPR:
        raise single_expression_error

    args = where.args or ()
    first = args[0] if args else None
    if not (
        isinstance(first, ast.A_Const) and isinstance(first.val, ast.Boolean) and first.val.boolval
    ):
        raise single_expression_error

    allowed_functions = frozenset(name.lower() for name in allowed_functions)
    allowed_operators = frozenset(name.upper() for name in allowed_operators)
    used_functions: set[str] = set()
    used_operators: set[str] = set()
    grammar_nodes: set[int] = set()

    for node in args[1:]:
        for child in _walk(node):
            _validate_node(
                child,
                allowed_functions,
                allowed_operators,
                used_functions,
                used_operators,
                grammar_nodes,
            )

    return ValidatedWhere(
        expression,
        tuple(sorted(used_functions)),
        tuple(sorted(used_operators)),
    )


@lru_cache(maxsize=WHERE_VALIDATION_CACHE_SIZE)
def _validate_where_cached(
    expression: str, functions: tuple[str, ...], operators: tuple[str, ...]
) -> ValidatedWhere:
    return validate_where_expression(expression, functions, operators)


def validate_where_cached(
    expression: str,
    allowed_functions: Iterable[str],
    allowed_operators: Iterable[str],
) -> ValidatedWhere:
    """Validate a stored expression at query time, caching the result in the worker.

    The cache key includes the expression and the full contents of both
    allowlists. A changed allowlist or expression therefore cannot return a
    stale result, and no cross-transaction state is stored on the layer.
    """
    return _validate_where_cached(
        expression.strip(),
        tuple(sorted(set(name.lower() for name in allowed_functions))),
        tuple(sorted(set(name.upper() for name in allowed_operators))),
    )


validate_where_cached.cache_info = _validate_where_cached.cache_info
validate_where_cached.cache_clear = _validate_where_cached.cache_clear
