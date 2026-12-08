# // crater >= 2.4.0.dev0

from pathlib import Path

from ngwdocker import PackageBase
from ngwdocker.base import AppImage
from ngwdocker.util import copyfiles, git_ls_files


class Package(PackageBase):
    pass


@AppImage.on_apt.handler
def on_apt(event: AppImage.on_apt) -> None:
    event.add_rustup()
    event.add_chrome_for_testing()

    event.package(
        # uWSGI internal routing support
        "libpcre2-8-0",
        "libpcre2-dev",
        # For msgfmt and development
        "gettext",
        # PDF to image conversion
        "ghostscript",
    )


@AppImage.on_user_dir.handler
def on_user_dir(event: AppImage.on_user_dir) -> None:
    nextgisweb_package = event.context.packages["nextgisweb"]

    font = nextgisweb_package.settings.get("font")
    if font is not None:
        fontpath = Path(font)
        copyfiles([fontpath], event.source / "build" / "font", fontpath)


@AppImage.on_package_files.handler
def on_package_files(event: AppImage.on_package_files) -> None:
    if event.package.name != "nextgisweb" or not event.context.is_development():
        return

    event.files.extend(git_ls_files(event.package.path / "crate"))


@AppImage.on_virtualenv.handler
def on_virtualenv(event: AppImage.on_virtualenv) -> None:
    event.prologue(
        f"{event.pip} install setuptools packaging",
        f"gdal_numpy_spec=$(cd package/nextgisweb; {event.path}/bin/python setup.py gdal_numpy_spec)",
        f"{event.pip} install \"$(echo $gdal_numpy_spec | cut -d ' ' -f 2)\"",
        f"{event.pip} install --no-build-isolation \"$(echo $gdal_numpy_spec | cut -d ' ' -f 1)\"",
    )

    # Build native MVT encoder from source with a temporary Rust toolchain, which is removed in the
    # same layer. The toolchain version is pinned by rust-toolchain.toml.

    event.rust_configure()

    event.requirement("$CRATER_ROOT/package/nextgisweb/crate/mvt", prepend=True)

    event.prologue(
        "corepack enable --install-directory $CRATER_ROOT/bin pnpm",
        "mkdir -p $CRATER_ROOT/.config/pnpm",
        "echo 'symlinkedLockfileTargetDirs: [/]' > $CRATER_ROOT/.config/pnpm/config.yaml",
    )

    event.epilogue(
        "ln -s package/nextgisweb/.prettierrc.cjs $CRATER_ROOT/",
        "ln -s package/nextgisweb/eslint.config.ts $CRATER_ROOT/",
    )
