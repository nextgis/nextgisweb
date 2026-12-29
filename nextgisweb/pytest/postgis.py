import pytest

__all__ = ["ngw_postgis_engine_cleanup"]


@pytest.fixture(autouse=True)
def ngw_postgis_engine_cleanup():
    """Dispose engines cached by PostgisConnection after each test."""
    yield

    from nextgisweb.env.environment import env

    environment = env()
    if environment is not None and environment.initialized:
        from nextgisweb.postgis import PostgisComponent

        environment.component(PostgisComponent).dispose_engines()
