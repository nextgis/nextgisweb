import pytest

__all__ = ["ngw_postgis_engine_cleanup"]


@pytest.fixture(autouse=True)
def ngw_postgis_engine_cleanup():
    """Dispose engines cached by PostgisConnection after each test."""
    yield

    from nextgisweb.env.environment import env

    environment = env()
    comp = (
        None
        if environment is None or not environment.initialized
        else environment.components.get("postgis")
    )
    if comp is None:
        return

    comp.dispose_engines()
