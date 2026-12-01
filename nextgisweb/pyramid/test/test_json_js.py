import json

import pytest
from mako.template import Template
from markupsafe import Markup

from ..view import json_js


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("<", r'"\u003c"'),
        (">", r'"\u003e"'),
        ("&", r'"\u0026"'),
        ("'", r'"\u0027"'),
        ("\u2028", r'"\u2028"'),
        ("\u2029", r'"\u2029"'),
    ],
)
def test_escape(value, expected):
    result = json_js(value)

    assert isinstance(result, Markup)
    assert result == expected


@pytest.mark.parametrize("pretty", [False, True])
def test_roundtrip(pretty):
    value = {
        "<key>": [
            "</script>",
            "<>&'\u2028\u2029",
            '"\\\n\t',
            r"\u003c",
            "&lt;",
            "Hello 😀",
            42,
            True,
            None,
        ],
    }

    result = json_js(value, pretty=pretty)

    assert json.loads(result) == value
    assert not any(char in result for char in "<>&'\u2028\u2029")


def test_pretty():
    value = {"key": [1, 2, 3]}

    assert "\n" not in json_js(value)
    assert "\n" in json_js(value, pretty=True)


@pytest.mark.parametrize(
    "expression",
    ["${json_js(value)}", "${value | n, json_js}"],
)
def test_mako(expression):
    template = Template(expression, default_filters=["h"])
    result = template.render(value="</script>", json_js=json_js)

    assert result == r'"\u003c/script\u003e"'
