from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from inspect import signature
from typing import Any, Protocol

from msgspec import Struct, defstruct

from nextgisweb.env import Component
from nextgisweb.env.package import pkginfo
from nextgisweb.lib.imptool import module_from_stack

from .tomb import Request


class _CSCallable[C: Component](Protocol):
    def __call__(self, comp: C, request: Request) -> Any: ...


registry = defaultdict[str, dict[str, _CSCallable]](dict)


def client_setting(name: str, *, stacklevel: int = 0) -> Callable[[_CSCallable], _CSCallable]:
    module = module_from_stack(stacklevel)
    comp_id = pkginfo.component_by_module(module, required=True)

    def decorator(func: _CSCallable) -> _CSCallable:
        registry[comp_id][name] = func
        return func

    return decorator


def struct_type(comp: Component) -> type[Struct] | None:
    fields = list[tuple[str, Any]]()
    for name, func in registry[comp.identity].items():
        func_sig = signature(func, eval_str=True)
        comp_annotation = func_sig.parameters["comp"].annotation
        assert issubclass(comp_annotation, type(comp)), f"{func} invalid 'comp' annotation"
        return_type = func_sig.return_annotation
        fields.append((name, return_type))

    if len(fields) == 0:
        return None

    return defstruct(
        f"{comp.basename}ClientSettings",
        fields,
        tag=comp.identity,
        tag_field="component",
        module=f"{comp.module}.api",
    )


def evaluate[S: Struct](comp: Component, request: Request, *, struct_type: type[S]) -> S:
    field_values = {}
    for name, func in registry[comp.identity].items():
        field_values[name] = func(comp, request)
    return struct_type(**field_values)
