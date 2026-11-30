import pytest

from nextgisweb.env import DBSession

from nextgisweb.core.component import SETTING_NOT_FOUND, SETTINGS_CACHE_KEY

test_comp = "test"
test_name = "setting"


@pytest.fixture(scope="module", autouse=True)
def reset(ngw_env):
    yield

    ngw_env.core.settings_delete(test_comp, test_name)


@pytest.mark.parametrize(
    "value",
    (
        True,
        False,
        "abc",
        123,
        {"key": "value"},
        [1, "a", {"k": 0}],
        {"we": {"need": {"to": {"go": "deeper"}}}},
    ),
)
def test_setting(value, ngw_env):
    ngw_env.core.settings_set(test_comp, test_name, value)
    assert ngw_env.core.settings_get(test_comp, test_name) == value


def test_setting_float(ngw_env):
    value = 1.23
    ngw_env.core.settings_set(test_comp, test_name, value)
    assert pytest.approx(ngw_env.core.settings_get(test_comp, test_name)) == value


def test_settings_cache_in_info(ngw_env):
    missing = ("__test_settings_cache_in_info__", "missing")
    with pytest.raises(KeyError):
        ngw_env.core.settings_get(*missing)

    cache = DBSession().info[SETTINGS_CACHE_KEY]
    assert cache[missing] is SETTING_NOT_FOUND
    assert ngw_env.core.settings_get(*missing, default=None) is None

    ngw_env.core.settings_set(test_comp, test_name, "cached")
    assert ngw_env.core.settings_get(test_comp, test_name) == "cached"

    cache = DBSession().info[SETTINGS_CACHE_KEY]
    assert cache[(test_comp, test_name)] == "cached"

    ngw_env.core.settings_set(test_comp, test_name, "updated")
    assert ngw_env.core.settings_get(test_comp, test_name) == "updated"

    cache = DBSession().info[SETTINGS_CACHE_KEY]
    assert cache[(test_comp, test_name)] == "updated"

    ngw_env.core.settings_delete(test_comp, test_name)
    assert ngw_env.core.settings_get(test_comp, test_name, default="deleted") == "deleted"
    assert ngw_env.core.settings_get(test_comp, test_name, default="again") == "again"

    cache = DBSession().info[SETTINGS_CACHE_KEY]
    assert cache[(test_comp, test_name)] is SETTING_NOT_FOUND
