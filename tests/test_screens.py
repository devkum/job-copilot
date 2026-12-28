"""The screens in web/dist were built from the newest source files in web/src."""

import hashlib

import config

WEB = config.PROJECT_ROOT / "web"


def test_the_built_screens_are_up_to_date():
    built_from = dict(reversed(line.split(" ", 1)) for line in
                      (WEB / "dist" / "built-from.txt").read_text(encoding="utf-8").splitlines())
    now = {file.relative_to(WEB).as_posix(): hashlib.sha256(
        file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16] for file in (WEB / "src").rglob("*") if file.is_file()}
    assert built_from == now, "Something in web/src changed. Run 'npm run build' in the web folder."
