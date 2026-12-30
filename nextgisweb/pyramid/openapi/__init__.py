from collections import defaultdict
from collections.abc import Callable
from inspect import isclass
from itertools import chain
from typing import Any, cast

from msgspec import NODEFAULT, UNSET
from msgspec.inspect import Metadata, type_info
from msgspec.json import schema_components
from msgspec.msgpack import Decoder as MsgpackDecoder
from pyramid.registry import Introspector

from nextgisweb.env import Component, inject
from nextgisweb.lib.apitype import ContentType as CType
from nextgisweb.lib.apitype import JSONType, annotate, iter_anyof, unannotate
from nextgisweb.lib.apitype import StatusCode as SCode
from nextgisweb.lib.apitype.util import decompose_union

from ..component import PyramidComponent
from ..tomb import Response, is_json_type, iter_routes
from .docstring import Docstring


def _apply_json_content_type(ct: CType, tdef: Any) -> CType:
    if ct == CType.EMPTY and is_json_type(unannotate(tdef)):
        return CType.JSON
    return ct


def _del_if_none(obj: dict, *keys: str) -> None:
    for key in keys:
        if obj.get(key, NODEFAULT) is None:
            del obj[key]


def _del_if_false(obj: dict, *keys: str) -> None:
    for key in keys:
        if obj.get(key, NODEFAULT) is False:
            del obj[key]


def _pfact(pin: str, **defaults) -> tuple[list[dict], Callable]:
    res = []

    def _append(name: str, **kwargs) -> None:
        obj = {}
        obj["in"] = pin
        obj["name"] = name
        obj.update(defaults)
        obj.update(kwargs)
        _del_if_none(obj, "description")
        _del_if_false(obj, "deprecated")
        res.append(obj)

    return res, _append


def _ctag(cid: str) -> str:
    return Component.registry[cid].basename


def _context_str(context: Any) -> str | None:
    if context is None:
        return None
    if identity := getattr(context, "identity", None):
        return identity
    return context.__name__


def _context_param(value: str) -> dict[str, Any]:
    desc = "OpenAPI discriminator for overloaded operations ignored during request processing"
    return {"schema": {"type": "string", "enum": [value]}, "description": desc}


@inject()
def openapi(
    introspector: Introspector, prefix: str = "/api/", *, comp: PyramidComponent = inject.arg()
) -> dict[str, Any]:
    doc: dict[str, Any] = {"openapi": "3.1.0"}

    info = doc["info"] = {}
    distr = comp.env.options.with_prefix("distribution")
    info["title"] = distr.get("description", "NextGIS Web")
    info["version"] = distr.get("version", "0.0.0.dev0")

    paths = doc["paths"] = defaultdict(dict)
    components = doc["components"] = {}

    schema_refs = []

    def schema_ref(tdef: Any, default: Any = UNSET) -> dict[str, Any]:
        if tdef is JSONType:
            return {}

        ref = {}
        if default not in (UNSET, NODEFAULT):
            ref["default"] = default

        schema_refs.append((tdef, ref))
        return ref

    def schema_for_json(ct: CType, tdef: Any, *, response: bool = False) -> dict[str, Any]:
        result = {}
        if ct == CType.JSON:
            if response and len(union := decompose_union(tdef, annotated=True)) > 1:
                # Workaround for response union types which MsgSpec unable to
                # decode. But it doesn't need to decode them, just encode!
                try:
                    MsgpackDecoder(tdef)
                except TypeError as exc:
                    assert exc.args[0].startswith("Type unions may not contain ")
                    result["schema"] = {"oneOf": [schema_ref(m) for m in union]}
                    return result

            origin = unannotate(tdef)
            if not isclass(origin) or not issubclass(origin, Response):
                result["schema"] = schema_ref(tdef)

        return result

    # Paths
    for route in iter_routes(introspector):
        if not route.itemplate.startswith(prefix):
            continue

        # Operations
        for view in route.views:
            if not isinstance(view.method, str) or not view.openapi:
                continue

            # Path parameters
            view_path_params_renamed = {p.name: p for p in view.path_params.values()}
            p_params, p_param = _pfact("path", required=True)
            for pname, pobj in route.path_params.items():
                ptype = pobj.type
                if (pvobj := view_path_params_renamed.get(pname)) is not None:
                    ptype = annotate(ptype, pvobj.extras)
                p_kwargs = {}
                ti = type_info(ptype)
                if isinstance(ti, Metadata) and (ejs := ti.extra_json_schema):
                    if desc := ejs.get("description"):
                        p_kwargs.update(description=desc)
                p_param(pname, schema=schema_ref(ptype), **p_kwargs)

            o_params, o_param = _pfact("query", explode=False)

            # Handle operation overloading
            oper_pattern = route.ktemplate
            oper_context = _context_str(view.context)
            assert isinstance(route.overloaded, bool)
            if route.overloaded:
                assert oper_context is not None
                oper_pattern += f"?context={oper_context}"
                o_param("context", **_context_param(oper_context))

            # Create operation object
            oper: dict[str, Any] = {
                "tags": [_ctag(view.component)],
                "deprecated": view.deprecated,
            }

            # Register operation at path
            paths[oper_pattern][view.method.lower()] = oper

            # Parse function docstring
            dstr = Docstring(view.func)
            oper["summary"] = dstr.short
            oper["description"] = dstr.long

            # Add extended properties
            oper["x-nextgisweb-route"] = route.name
            oper["x-nextgisweb-overloaded"] = route.overloaded
            oper["x-nextgisweb-component"] = view.component
            oper["x-nextgisweb-context"] = oper_context

            _del_if_none(oper, "summary", "description", "x-nextgisweb-context")
            _del_if_false(oper, "deprecated", "x-nextgisweb-overloaded")

            # Operation parameters
            for param in chain(*(p.spreaded for p in view.query_params.values())):
                ti = type_info(param.type)
                ejs = ti.extra_json_schema if isinstance(ti, Metadata) else {}
                assert isinstance(ejs, dict)

                if (pdesc := dstr.params.get(param.name)) is None:
                    pdesc = ejs.get("description")

                o_param(
                    param.name,
                    style=param.style.value,
                    required=param.required,
                    schema=schema_ref(param.type, param.default),
                    description=pdesc,
                    deprecated=ejs.get("deprecated", False),
                )

            # Merge path and operation parameters
            oper["parameters"] = p_params + o_params

            # Request body
            if btype := view.body_type:
                rbody = oper["requestBody"] = {}
                rbody_content = rbody["content"] = {}
                for t, ct in iter_anyof(btype, CType()):
                    ct = _apply_json_content_type(ct, t)
                    rbody_content[str(ct)] = schema_for_json(ct, t)
                    rbody["required"] = True

            # Responses
            responses = defaultdict(lambda: cast(dict, {"content": defaultdict(list)}))
            oper["responses"] = responses
            if rtype := view.return_type:
                for t, sc, ct in iter_anyof(rtype, SCode(200), CType()):
                    ct = _apply_json_content_type(ct, t)
                    response = responses[str(sc)]
                    response["description"] = dstr.returns
                    _del_if_none(response, "description")
                    if ct != CType.EMPTY:
                        response["content"][str(ct)].append(schema_for_json(ct, t, response=True))

    # Sort paths by path components
    doc["paths"] = dict(sorted(paths.items(), key=lambda i: i[0].split("/")))

    # Expand schema references
    schemas, components["schemas"] = schema_components(
        [i[0] for i in schema_refs],
        ref_template="#/components/schemas/{name}",
    )

    for pschema, r in zip(schemas, [i[1] for i in schema_refs]):
        r.update(pschema)

    for path_obj in doc["paths"].values():
        for meth_object in path_obj.values():
            for sc, sc_obj in meth_object["responses"].items():
                for ct, ct_arr in list(sc_obj["content"].items()):
                    subst = None
                    if len(ct_arr) == 1:
                        subst = ct_arr[0]
                    else:
                        one_off = [ct_itm["schema"] for ct_itm in ct_arr]
                        subst = {"schema": {"oneOf": one_off}}
                    sc_obj["content"][ct] = subst

    return doc
