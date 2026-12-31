from __future__ import annotations

import re
from datetime import datetime, time
from enum import Enum
from textwrap import dedent
from typing import Annotated, Any, Literal, NewType

import pytest
from msgspec import UNSET, Struct, UnsetType, field

from nextgisweb.lib.apitype import Gap, fillgap

from ..tsgen import TSExport, TSGenerator


class Choice(Enum):
    FOO = "foo"
    BAR = "bar"


class Item(Struct):
    id: int


class Node(Struct):
    next: Node | None = None


NewTypeInt = NewType("NewTypeInt", int)
NewTypeNested = NewType("NewTypeNested", NewTypeInt)
NewTypeDeep = NewType("NewTypeDeep", NewTypeNested)

type StringAlias = str
type StringListAlias = list[StringAlias]


def compiled(tsgen: TSGenerator) -> dict[str, str]:
    return {m.name: m.code for m in tsgen.compile()}


def ts_inline(tdef: Any) -> str:
    tsgen = TSGenerator()
    tsgen.add(tdef, export=("m", "T"))
    match = re.search(r"export type T = (.*);\n}\n\Z", compiled(tsgen)["m"], re.DOTALL)
    assert match is not None
    return dedent("  " + match[1]).lstrip()


def assert_ts_equal(actual: str, expected: str) -> None:
    assert actual.strip() == dedent(expected).strip()


@pytest.mark.parametrize(
    "tdef, expected",
    (
        pytest.param(str, "string", id="str"),
        pytest.param(int, "number", id="int"),
        pytest.param(float, "number", id="float"),
        pytest.param(bool, "boolean", id="bool"),
        pytest.param(type(None), "null", id="none"),
        pytest.param(Any, "any", id="any"),
        pytest.param(UnsetType, "never", id="unset"),
        pytest.param(bytes, "string", id="bytes"),
        pytest.param(datetime, "string", id="datetime"),
        pytest.param(time, "string", id="time"),
        pytest.param(complex, "unknown", id="unknown"),
        pytest.param(NewTypeInt, "number", id="newtype"),
        pytest.param(NewTypeNested, "number", id="newtype-nested"),
        pytest.param(NewTypeDeep, "number", id="newtype-deep"),
        pytest.param(Literal["a", "b"], '("a" | "b")', id="literal"),
        pytest.param(Choice, '("foo" | "bar")', id="enum"),
        pytest.param(list[str], "(string)[]", id="list"),
        pytest.param(set[str], "(string)[]", id="set"),
        pytest.param(tuple[int, str], "[number /* int */, string]", id="tuple"),
        pytest.param(dict, "Record<string, any>", id="dict"),
        pytest.param(dict[str, bool], "Record<string, boolean>", id="dict-args"),
        pytest.param(str | None, "string | null", id="union"),
    ),
)
def test_type_mapping(tdef, expected):
    assert ts_inline(tdef) == expected


def test_type_alias():
    tsgen = TSGenerator()
    tsgen.add(StringListAlias)

    assert_ts_equal(
        compiled(tsgen)["@nextgisweb/jsrealm/type/api"],
        """\
        declare module "@nextgisweb/jsrealm/type/api" {
          export {};
          export type StringAlias = string;
          export type StringListAlias = (StringAlias)[];
        }
        """,
    )


def test_filled_gap():
    GapType = Gap("GapType", str)
    assert ts_inline(GapType) == "unknown"

    fillgap(GapType, int)
    assert ts_inline(GapType) == "number"

    GapNested = NewType("GapNested", GapType)
    assert ts_inline(GapNested) == "number"


def test_reexport_to_other_module():
    tsgen = TSGenerator()
    tsgen.add(Item, export=("ma", "Foo"))
    tsgen.add(Item, export=("mb", "Bar"))
    modules = compiled(tsgen)

    assert "Bar" not in modules["ma"]
    assert_ts_equal(
        modules["mb"],
        """\
        declare module "mb" {
          import type * as _ma from "ma";

          export {};

          export type Bar = _ma.Foo;
        }
        """,
    )


def test_alias_and_default_in_same_module():
    tsgen = TSGenerator()
    for name in ("User", "Account", "default"):
        tsgen.add(Item, export=("m", name))

    assert_ts_equal(
        compiled(tsgen)["m"],
        """\
        declare module "m" {
          export {};
          export type User = {id: number /* int */};

          export type Account = User;
          export default User;
        }
        """,
    )


def test_repeated_export_is_not_duplicated():
    tsgen = TSGenerator()
    for _ in range(2):
        tsgen.add(Item, export=("a", "Item"))
        tsgen.add(Item, export=("b", "Alias"))
    modules = compiled(tsgen)

    assert modules["a"].count("export type Item =") == 1
    assert modules["b"].count("export type Alias =") == 1


def test_auto_export():
    Auto = Enum("Auto", {"FOO": "foo", "BAR": "bar"})
    External = Enum("External", {"FOO": "foo"}, module="external")
    Private = Enum("_Private", {"FOO": "foo"})

    tsgen = TSGenerator()
    tsgen.add(Auto)
    tsgen.add(Private)
    tsgen.add(External)

    assert compiled(tsgen) == {
        "@nextgisweb/jsrealm/type/api": dedent("""\
            declare module "@nextgisweb/jsrealm/type/api" {
              export {};
              export type Auto = ("foo" | "bar");
            }
        """),
    }


def test_annotated_export():
    tsgen = TSGenerator()
    tsgen.add(Annotated[str, TSExport("Id", module="@m")])

    assert_ts_equal(
        compiled(tsgen)["@m"],
        """\
        declare module "@m" {
          export {};
          export type Id = string;
        }
        """,
    )


def test_annotated_export_default_name():
    tsgen = TSGenerator()
    tsgen.add(Annotated[Item, TSExport(module="@m")])

    assert "export type Item = _jsrealm.Item;" in compiled(tsgen)["@m"]


def test_annotated_export_of_cached_type():
    tsgen = TSGenerator()
    cached = tsgen.add(str)

    assert tsgen.add(Annotated[str, TSExport("Id", module="@m")]) is cached
    assert "export type Id = string;" in compiled(tsgen)["@m"]


def test_multiple_annotations():
    tsgen = TSGenerator()
    tsgen.add(Annotated[str, "ignored", TSExport("A", module="@a"), TSExport("B", module="@b")])
    modules = compiled(tsgen)

    assert modules.keys() == {"@a", "@b"}
    assert "export type A = string;" in modules["@a"]
    assert "export type B = __a.A;" in modules["@b"]


def test_add_returns_cached_type():
    tsgen = TSGenerator()
    assert tsgen.add(Item) is tsgen.add(Item)
    assert tsgen.add(int | str) is tsgen.add(str | int)


def test_optional_union_reuses_exported_type():
    tsgen = TSGenerator()
    exported = tsgen.add(int | str, export=("m", "Value"))
    optional = tsgen.add(int | str | UnsetType)

    assert optional.undefined_excluded is exported
    assert tsgen.add(int | str) is exported


def test_recursive_struct():
    assert_ts_equal(ts_inline(Node), "{next: T | null}")


def test_struct_optional_fields():
    class Optional(Struct):
        required: str | None
        optional: str | UnsetType = UNSET
        nullable: str | None | UnsetType = UNSET
        skipped: UnsetType = UNSET

    assert_ts_equal(
        ts_inline(Optional),
        """\
        {
          required: string | null;
          optional?: string;
          nullable?: string | null;
        }
        """,
    )


def test_struct_renamed_fields():
    class Renamed(Struct, rename="camel"):
        display_name: str

    assert_ts_equal(ts_inline(Renamed), "{displayName: string}")


@pytest.mark.parametrize("encoded", ("default", "with-dash", "1st"))
def test_struct_quoted_fields(encoded):
    class Quoted(Struct):
        value: str = field(name=encoded)
        other: str

    assert_ts_equal(
        ts_inline(Quoted),
        f"""\
        {{
          "{encoded}": string;
          "other": string;
        }}
        """,
    )


def test_struct_tag():
    class Tagged(Struct, tag="point"):
        foo: str

    assert_ts_equal(
        ts_inline(Tagged),
        """\
        {
          type: "point";
          foo: string;
        }
        """,
    )


def test_struct_array_like():
    class Pair(Struct, array_like=True):
        foo: str
        bar: bool

    assert_ts_equal(
        ts_inline(Pair),
        """\
        [
          foo: string,
          bar: boolean,
        ]
        """,
    )


@pytest.mark.parametrize(
    "array_like, expected",
    ((False, "Record<string, never>"), (True, "[]")),
)
def test_struct_empty(array_like, expected):
    class Empty(Struct, array_like=array_like):
        pass

    assert_ts_equal(ts_inline(Empty), expected)


def test_imports_are_sorted_and_unique():
    tsgen = TSGenerator()
    tsgen.add(Item, export=("mz", "Item"))
    tsgen.add(Choice, export=("ma", "Color"))
    tsgen.add(tuple[Item, Choice, Item], export=("m", "T"))

    assert_ts_equal(
        compiled(tsgen)["m"],
        """\
        declare module "m" {
          import type * as _ma from "ma";
          import type * as _mz from "mz";

          export {};
          export type T = [_mz.Item, _ma.Color, _mz.Item];
        }
        """,
    )


@pytest.mark.parametrize(
    "name, expected",
    (
        ("@nextgisweb/foo/type/api", "_foo"),
        ("@nextgisweb/bar/type/route", "_bar_type_route"),
    ),
)
def test_module_namespace(name, expected):
    assert TSGenerator().module(name).ns == expected


def test_struct_quoted_tag_field():
    class Tagged(Struct, tag_field="return", tag="point"):
        foo: str
        bar: str

    assert '"return": "point"' in ts_inline(Tagged)


def test_variadic_tuple():
    assert_ts_equal(ts_inline(tuple[int, ...]), "(number /* int */)[]")


def test_export_name_conflict():
    tsgen = TSGenerator()
    tsgen.add(int, export=("m", "Value"))

    with pytest.raises(ValueError):
        tsgen.add(str, export=("m", "Value"))
