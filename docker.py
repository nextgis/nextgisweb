# // crater >= 2.3.0.dev2

from pathlib import Path
from textwrap import dedent, indent

from ngwdocker import PackageBase
from ngwdocker.base import AppImage
from ngwdocker.util import copyfiles, git_ls_files


class Package(PackageBase):
    pass


@AppImage.on_apt.handler
def on_apt(event):
    event.add_rustup()

    event.package(
        # uWSGI internal routing support
        "libpcre2-8-0",
        "libpcre2-dev",
        # For msgfmt and development
        "gettext",
        # For Chrome installation
        "jq",
        "unzip",
    )

    event.pop()

    # Chrome for PDF generation

    event.package(
        "ghostscript",
        "libasound2t64",
        "libatk-bridge2.0-0",
        "libatk1.0-0",
        "libxcomposite1",
        "libxdamage1",
        "libxfixes3",
        "libxrandr2",
    )

    cft_url = "https://storage.googleapis.com/chrome-for-testing-public"
    cft_api = "https://googlechromelabs.github.io/chrome-for-testing"
    event.setarg("CHROME_FOR_TESTING_URL", event.image.context.get_url(cft_url))
    event.setarg("CHROME_FOR_TESTING_API", event.image.context.get_url(cft_api))

    nextgisweb_package = event.image.context.packages["nextgisweb"]
    chrome_version = nextgisweb_package.settings.get("chrome_version", "stable")
    event.setarg("CHROME_FOR_TESTING_VERSION", chrome_version)

    ctf_sript = dedent(r"""
        set -euxo pipefail
        version=${CHROME_FOR_TESTING_VERSION}
        if [ "$version" = stable ]; then version=$(curl -fsSL "${CHROME_FOR_TESTING_API%/}/last-known-good-versions.json" | jq -er '.channels.Stable.version')
        elif printf '%s\n' "$version" | grep -Eq '^[0-9]+$'; then version=$(curl -fsSL "${CHROME_FOR_TESTING_API%/}/latest-versions-per-milestone.json" | jq -er --arg v "$version" '.milestones[$v].version')
        elif ! printf '%s\n' "$version" | grep -Eq '^[0-9]+(\.[0-9]+){3}$'; then echo "Invalid Chrome version: $version" >&2; exit 1; fi
        tmp=$(mktemp -d); trap "rm -rf $tmp" EXIT
        curl -fsSL "${CHROME_FOR_TESTING_URL%/}/${version}/linux64/chrome-headless-shell-linux64.zip" -o "$tmp/chrome.zip"
        unzip -q "$tmp/chrome.zip" -d "$tmp"
        mkdir -p /opt/chrome
        cp -a "$tmp/chrome-headless-shell-linux64/." /opt/chrome/
        ln -sfn /opt/chrome/chrome-headless-shell /usr/local/bin/chrome
    """).strip()
    event.command("( : ", *indent(ctf_sript, "    ").splitlines(), ")")

    # Enable pnpm, which will be downloaded later
    event.cleanup("corepack enable pnpm")


@AppImage.on_user_dir.handler
def on_user_dir(event):
    nextgisweb_package = event.image.context.packages["nextgisweb"]

    font = nextgisweb_package.settings.get("font")
    if font is not None:
        fontpath = Path(font)
        copyfiles([fontpath], event.source / "build" / "font", fontpath)


@AppImage.on_package_files.handler
def on_package_files(event):
    if event.package.name != "nextgisweb" or not event.image.context.is_development():
        return

    event.files.extend(git_ls_files(event.package.path / "crate"))


@AppImage.on_virtualenv.handler
def on_virtualenv(event):
    pip_install = f"{event.path}/bin/pip install"
    event.before_install(
        f"{pip_install} setuptools packaging",
        f"gdal_numpy_spec=$(cd package/nextgisweb; {event.path}/bin/python setup.py gdal_numpy_spec)",
        f"{pip_install} \"$(echo $gdal_numpy_spec | cut -d ' ' -f 2)\"",
        f"{pip_install} --no-build-isolation \"$(echo $gdal_numpy_spec | cut -d ' ' -f 1)\"",
    )

    # Build native MVT encoder from source with a temporary Rust toolchain, which is removed in the
    # same layer. The toolchain version is pinned by rust-toolchain.toml.
    event.rust_configure()
    event.requirement("$CRATER_ROOT/package/nextgisweb/crate/mvt")

    event.before_install(
        "mkdir -p $CRATER_ROOT/.config/pnpm",
        "echo 'symlinkedLockfileTargetDirs: [/]' > $CRATER_ROOT/.config/pnpm/config.yaml",
    )

    event.after_install(
        "ln -s package/nextgisweb/.prettierrc.cjs $CRATER_ROOT/",
        "ln -s package/nextgisweb/eslint.config.ts $CRATER_ROOT/",
    )
