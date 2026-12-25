import re
from collections.abc import Collection, Container, Iterable, Iterator
from functools import lru_cache
from typing import Protocol

from msgspec import Struct, field
from pglast import Error as PgError
from pglast import ast, enums, parse_sql, scan
from pglast.parser import Token

from nextgisweb.env import gettext, gettextf
from nextgisweb.lib.i18n import TrStr, TrTpl

from nextgisweb.core.exception import ValidationError

MAX_LENGTH = 4096
VALIDATION_CACHE_SIZE = 256

# Always allowed functions and operators for WHERE expressions.
_DEFAULT_ALLOWED_FUNCTIONS = frozenset(
    (
        "abs",
        "age",
        "array_length",
        "ceil",
        "ceiling",
        "char_length",
        "concat_ws",
        "concat",
        "date_part",
        "date_trunc",
        "floor",
        "initcap",
        "jsonb_extract_path_text",
        "jsonb_extract_path",
        "jsonb_typeof",
        "left",
        "length",
        "lower",
        "md5",
        "now",
        "octet_length",
        "power",
        "replace",
        "reverse",
        "right",
        "round",
        "split_part",
        "sqrt",
        "strpos",
        "substr",
        "timezone",
        "to_char",
        "to_date",
        "to_number",
        "to_timestamp",
        "translate",
        "trunc",
        "upper",
        # Functions used by special SQL syntax
        "extract",  # EXTRACT(YEAR FROM ts)
        "overlay",  # OVERLAY(str PLACING 'x' FROM 2 FOR 1)
        "position",  # POSITION('x' IN str)
        "substring",  # SUBSTRING(str FROM 2 FOR 3)
        "like_escape",  # str LIKE 'x!_%' ESCAPE '!'
        "btrim",  # TRIM(BOTH 'x' FROM str)
        "ltrim",  # TRIM(LEADING 'x' FROM str)
        "rtrim",  # TRIM(TRAILING 'x' FROM str)
        # Special SQL expressions validated as functions
        "coalesce",  # COALESCE(a, b)
        "nullif",  # NULLIF(a, b)
        # Min/Max expressions
        "greatest",  # GREATEST(a, b)
        "least",  # LEAST(a, b)
        # SQL value functions, see _SQL_VALUE_FUNCTION_NAMES for mapping
        "current_date",  # CURRENT_DATE
        "current_time",  # CURRENT_TIME or CURRENT_TIME(3)
        "current_timestamp",  # CURRENT_TIMESTAMP or CURRENT_TIMESTAMP(3)
        "localtime",  # LOCALTIME or LOCALTIME(3)
        "localtimestamp",  # LOCALTIMESTAMP or LOCALTIMESTAMP(3)
    )
)

# Always allowed operators for WHERE expressions.
_DEFAULT_ALLOWED_OPERATORS = frozenset(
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

# Some SQL functions have dedicated AST nodes instead of FuncCall. Map them to
# their SQL names so they are checked against the same function allowlist.
_MINMAX_FUNCTION_NAMES = {
    enums.MinMaxOp.IS_GREATEST: "greatest",
    enums.MinMaxOp.IS_LEAST: "least",
}

_SQL_VALUE_FUNCTION_NAMES = {
    op: op.name.removeprefix("SVFOP_").removesuffix("_N").lower()
    for op in enums.SQLValueFunctionOp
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


# Expression kinds like IN, LIKE and BETWEEN are grammar, not extensible
# operators, so they are always allowed.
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
# checked in _ensure_node_valid() against the function or operator allowlists.
# Attributes not listed here must be empty, so unknown constructs are rejected.
_ALLOWED_NODE_ATTRS: dict[type[ast.Node], frozenset[str]] = {
    node_type: frozenset(attrs)
    for node_type, attrs in (
        (ast.A_Const, ("isnull", "val")),
        (
            ast.A_Expr,
            ("kind", "name", "lexpr", "rexpr", "rexpr_list_start", "rexpr_list_end"),
        ),
        (ast.Boolean, ("boolval",)),
        (ast.BooleanTest, ("arg", "booltesttype")),
        (ast.BoolExpr, ("boolop", "args")),
        (ast.CaseExpr, ("arg", "args", "defresult")),
        (ast.CaseWhen, ("expr", "result")),
        (ast.CoalesceExpr, ("args",)),
        (ast.ColumnRef, ("fields",)),
        (ast.Float, ("fval",)),
        (ast.FuncCall, ("funcname", "args", "funcformat")),
        (ast.Integer, ("ival",)),
        (ast.MinMaxExpr, ("op", "args")),
        (ast.NullTest, ("arg", "nulltesttype")),
        (ast.SQLValueFunction, ("op", "typmod")),
        (ast.String, ("sval",)),
        (ast.TypeCast, ("arg", "typeName")),
        # No setof, pct_type (%TYPE) or arrayBounds (arrays)
        (ast.TypeName, ("names", "typmods", "typemod")),
    )
}


_COMMENT_TOKENS = frozenset(("SQL_COMMENT", "C_COMMENT"))
_STRING_TOKENS = frozenset(("SCONST", "USCONST", "BCONST", "XCONST"))

# Pglast can't parse standalone expressions, so expressions are wrapped in a bare SELECT statement.
# Offset is used to adjust error positions due to the wrapping SELECT statement.
#
# - No surrounding brackets, because they would make expressions like 'foo) AND (bar' valid.
# - Semicolons such as 'foo = bar;' must be handled during tokenization, not parsing.
_WRAPPER_TEMPLATE = "SELECT {}"
_WRAPPER_OFFSET = _WRAPPER_TEMPLATE.find("{}")


class WhereAllowlist(Struct, kw_only=True, forbid_unknown_fields=True):
    """Names allowed in addition to the built-in defaults."""

    functions: list[str] = field(default_factory=list)
    operators: list[str] = field(default_factory=list)

    def validate_and_normalize(self) -> None:
        # Only strip whitespace; case normalization is performed during validation. This preserves
        # the original case for better readability in the UI, especially for PostGIS functions.
        def _normalize(names: Iterable[str], pattern: str, invalid_msg: TrTpl) -> list[str]:
            result = []
            for name in names:
                name = name.strip()
                if not re.fullmatch(pattern, name):
                    raise ValidationError(invalid_msg(name))
                result.append(name)
            return sorted(result)

        self.functions = _normalize(
            self.functions,
            r"[a-zA-Z_][a-zA-Z0-9_]*",
            gettextf("Invalid WHERE function: '{}'."),
        )

        self.operators = _normalize(
            self.operators,
            r"[~!@#%^&*+=`<>?|/-]+",
            gettextf("Invalid WHERE operator: '{}'."),
        )

    def is_empty(self) -> bool:
        return not self.functions and not self.operators


class WhereValidationError(ValidationError):
    title = gettext("Invalid WHERE expression")

    default_message = gettext("Invalid WHERE expression.")
    offset_message = gettextf("The error occurs at character position {offset} in the expression.")

    def __init__(
        self,
        message: TrStr | None = None,
        *,
        detail: TrStr | None = None,
        offset: int | None = None,
        node: ast.Node | None = None,
    ):
        message = message or self.default_message

        data = {}
        if sum(x is not None for x in (offset, node)) > 1:
            raise TypeError("Only one of 'offset' or 'node' should be provided.")
        elif node is not None:
            offset = _node_offset(node)

        if offset is not None:
            message = message + " " + self.offset_message(offset=offset + 1)
            data["offset"] = offset

        super().__init__(message=message, detail=detail, data=data)


class WhereSyntaxError(WhereValidationError):
    default_message = gettext("Invalid syntax in the WHERE expression.")


class WhereUnsupportedError(WhereValidationError):
    default_message = gettext("Unsupported construct in the WHERE expression.")


class FunctionNotAllowedError(WhereUnsupportedError):
    def __init__(self, name: str, *, node: ast.Node):
        super().__init__(
            message=gettextf("Function '{}' is not allowed in the WHERE expression.")(name),
            detail=gettext(
                "To use this function, add it to the list of allowed WHERE functions "
                "in the connection settings."
            ),
            node=node,
        )


class OperatorNotAllowedError(WhereUnsupportedError):
    def __init__(self, operator: str, *, node: ast.Node):
        super().__init__(
            message=gettextf("Operator '{}' is not allowed in the WHERE expression.")(operator),
            detail=gettext(
                "To use this operator, add it to the list of allowed WHERE operators "
                "in the connection settings."
            ),
            node=node,
        )


def _expr_offset(location: int | None, *, prefix_len: int = 0) -> int | None:
    if location is None:
        return None
    value = location - prefix_len
    return value if value >= 0 else None


def _node_offset(node: ast.Node) -> int | None:
    return _expr_offset(getattr(node, "location", None), prefix_len=_WRAPPER_OFFSET)


def _pg_error_offset(exc: PgError, *, prefix_len: int) -> int | None:
    args = exc.args
    if len(args) > 1 and isinstance(args[1], int):
        index = args[1]
    else:
        return None
    return _expr_offset(index, prefix_len=prefix_len)


def _ensure_tokens_valid(expression: str, tokens: list[Token]) -> None:
    if len(tokens) == 0:
        raise WhereSyntaxError(gettext("WHERE expression is empty."))

    for token in tokens:
        if token.name == "ASCII_59":  # Semicolon
            raise WhereSyntaxError(offset=token.start)

        if token.name in _COMMENT_TOKENS:
            raise WhereUnsupportedError(
                gettext("Comments are not allowed in the WHERE expression."),
                offset=token.start,
            )

        # Backslashes depend on standard_conforming_strings except in E'...'
        # and dollar-quoted strings, and pglast always assumes it's on.
        if token.name in _STRING_TOKENS:
            text = expression[token.start : token.end + 1]
            if "\\" in text and text[:1] not in ("E", "e", "$"):
                raise WhereUnsupportedError(
                    gettext(
                        "Backslashes are only supported in escaped (E'...') and dollar-quoted ($$...$$) strings."
                    ),
                    offset=token.start,
                )


class FnOpValidator(Protocol):
    def __call__(self, name: str) -> bool: ...


def _ensure_function_allowed(name: str, validator: FnOpValidator, *, node: ast.Node) -> None:
    if not validator(name.lower()):
        raise FunctionNotAllowedError(name, node=node)


def _is_node_attr_empty(value) -> bool:
    return value is None or value is False or value == [] or value == ()


def _check_node_attrs(node: ast.Node, allowed_attrs: Container[str]) -> bool:
    return all(
        _is_node_attr_empty(getattr(node, name))
        for name in type(node).__slots__  # ty: ignore[missing-attribute]
        if name != "location" and name not in allowed_attrs
    )


def _ensure_node_valid(
    node: ast.Node,
    *,
    fn_validator: FnOpValidator,
    op_validator: FnOpValidator,
) -> None:
    allowed_attrs = _ALLOWED_NODE_ATTRS.get(type(node))
    if allowed_attrs is None:
        raise WhereUnsupportedError(node=node)

    if not _check_node_attrs(node, allowed_attrs):
        msg = None

        # Clearer error message for aggregate and window functions
        if isinstance(node, ast.FuncCall) and (
            node.agg_star
            or node.agg_distinct
            or node.agg_filter
            or node.over
            or node.agg_order
            or node.agg_within_group
        ):
            msg = gettext(
                "Aggregate and window functions are not allowed in the WHERE expression."
            )

        raise WhereUnsupportedError(msg, node=node)

    if isinstance(node, ast.A_Expr):
        kind = node.kind
        assert kind is not None
        if kind not in _ALLOWED_EXPR_KINDS:
            raise WhereUnsupportedError(
                gettextf("Unsupported operator '{}' in the WHERE expression.")(kind.name),
                node=node,
            )

        if kind == enums.A_Expr_Kind.AEXPR_NULLIF:
            _ensure_function_allowed("nullif", fn_validator, node=node)

        elif kind == enums.A_Expr_Kind.AEXPR_OP:
            op_name = node.name
            assert op_name and len(op_name) >= 1
            op_sval = op_name[-1].sval
            if not op_validator(op_sval.lower()):
                raise OperatorNotAllowedError(op_sval, node=node)

    elif isinstance(node, ast.ColumnRef):
        fields = node.fields or ()
        if len(fields) != 1 or not isinstance(fields[0], ast.String):
            raise WhereValidationError(
                gettext("Table columns in the WHERE expression must be unqualified."),
                node=node,
            )

    elif isinstance(node, ast.FuncCall):
        funcname = node.funcname
        assert funcname and len(funcname) >= 1
        _ensure_function_allowed(funcname[-1].sval, fn_validator, node=node)

    elif isinstance(node, ast.TypeName):
        names = tuple(getattr(n, "sval", "?") for n in node.names or ())
        if len(names) == 2 and names[0] == "pg_catalog":
            names = names[1:]
        if len(names) != 1 or names[0] not in _ALLOWED_TYPES:
            qualname = ".".join(names)
            raise WhereUnsupportedError(
                gettextf("Type '{}' is not allowed in the WHERE expression.")(qualname),
                node=node,
            )

    elif isinstance(node, ast.CoalesceExpr):
        _ensure_function_allowed("coalesce", fn_validator, node=node)

    elif isinstance(node, ast.MinMaxExpr):
        minmax_fn = _MINMAX_FUNCTION_NAMES.get(node.op)
        assert minmax_fn is not None
        _ensure_function_allowed(minmax_fn, fn_validator, node=node)

    elif isinstance(node, ast.SQLValueFunction):
        sql_value_fn = _SQL_VALUE_FUNCTION_NAMES.get(node.op)
        assert sql_value_fn is not None
        _ensure_function_allowed(sql_value_fn, fn_validator, node=node)


def _get_expression_node(parsed: tuple[ast.RawStmt, ...]) -> ast.Node:
    if len(parsed) != 1:
        raise WhereSyntaxError(node=parsed[1] if len(parsed) > 1 else None)

    stmt = parsed[0].stmt
    if (
        not isinstance(stmt, ast.SelectStmt)
        or not _check_node_attrs(stmt, ("targetList", "op", "limitOption"))
        or stmt.op != enums.SetOperation.SETOP_NONE
        or stmt.limitOption != enums.LimitOption.LIMIT_OPTION_DEFAULT
    ):
        raise WhereSyntaxError(node=stmt)

    tlist = stmt.targetList or ()
    if len(tlist) != 1:
        raise WhereSyntaxError(node=tlist[1] if len(tlist) > 1 else None)

    tnode = tlist[0]
    if not isinstance(tnode, ast.ResTarget) or not _check_node_attrs(tnode, ("val",)):
        raise WhereSyntaxError(node=tnode)

    return tnode.val


def _walk_nodes(node: ast.Node | tuple | list | None) -> Iterator[ast.Node]:
    if isinstance(node, ast.Node):
        yield node
        for name in node:
            yield from _walk_nodes(getattr(node, name, None))
    elif isinstance(node, (tuple, list)):
        for item in node:
            yield from _walk_nodes(item)


class ValidatedWhere(Struct, frozen=True):
    expression: str
    functions: tuple[str, ...]
    operators: tuple[str, ...]


def validate_where_expression(
    expression: str,
    *,
    extra_functions: Collection[str] = (),
    extra_operators: Collection[str] = (),
) -> ValidatedWhere:
    if len(expression) > MAX_LENGTH:
        raise WhereUnsupportedError(
            gettextf("WHERE expression is too long, maximum length is {} characters.")(MAX_LENGTH)
        )

    try:
        tokens = scan(expression)
    except PgError as exc:
        raise WhereSyntaxError(
            offset=_pg_error_offset(exc, prefix_len=0),
        ) from None

    _ensure_tokens_valid(expression, tokens)

    query = _WRAPPER_TEMPLATE.format(expression)
    try:
        parsed = parse_sql(query)
    except PgError as exc:
        raise WhereSyntaxError(
            offset=_pg_error_offset(exc, prefix_len=_WRAPPER_OFFSET),
        ) from None

    allowed_fn = (
        _DEFAULT_ALLOWED_FUNCTIONS
        if not extra_functions
        else frozenset((*(n.lower() for n in extra_functions), *_DEFAULT_ALLOWED_FUNCTIONS))
    )

    allowed_op = (
        _DEFAULT_ALLOWED_OPERATORS
        if not extra_operators
        else frozenset((*(n.lower() for n in extra_operators), *_DEFAULT_ALLOWED_OPERATORS))
    )

    used_functions: set[str] = set()
    used_operators: set[str] = set()

    def _fn_validator(name: str | None) -> bool:
        if name is not None and name in allowed_fn:
            used_functions.add(name)
            return True
        return False

    def _op_validator(name: str | None) -> bool:
        if name is not None and name in allowed_op:
            used_operators.add(name)
            return True
        return False

    for child in _walk_nodes(_get_expression_node(parsed)):
        _ensure_node_valid(child, op_validator=_op_validator, fn_validator=_fn_validator)

    return ValidatedWhere(
        expression,
        tuple(sorted(used_functions)),
        tuple(sorted(used_operators)),
    )


@lru_cache(maxsize=VALIDATION_CACHE_SIZE)
def _validate_where_lru_cache(
    expression: str,
    extra_functions: tuple[str, ...],
    extra_operators: tuple[str, ...],
) -> ValidatedWhere:
    return validate_where_expression(
        expression,
        extra_functions=extra_functions,
        extra_operators=extra_operators,
    )


def validate_where_cached(
    expression: str,
    *,
    extra_functions: Iterable[str] = (),
    extra_operators: Iterable[str] = (),
) -> ValidatedWhere:
    """Validate a stored expression at query time, caching the result in the worker.

    The cache key includes the expression and the full contents of both
    allowlists. A changed allowlist or expression therefore cannot return a
    stale result, and no cross-transaction state is stored on the layer.
    """
    extra_functions = tuple(sorted(set(n.lower() for n in extra_functions)))
    extra_operators = tuple(sorted(set(n.lower() for n in extra_operators)))
    return _validate_where_lru_cache(expression, extra_functions, extra_operators)
