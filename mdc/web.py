"""Interface web (substitui o index.php)."""

from __future__ import annotations

from flask import Flask, Response, render_template, request

from . import __version__
from .generator import generate
from .options import (
    OS,
    Filesystem,
    Identification,
    Options,
    OptionsError,
    PartitionTable,
    parse_device_list,
    sequential_devices,
)

DEFAULTS = {
    "os": "linux",
    "mode": "count",
    "count": "1",
    "first": "sdb",
    "devices": "",
    "fs": "ext4",
    "table": "gpt",
    "ident": "uuid",
    "mount_prefix": "/disk",
    "label_prefix": "disk",
    "start": "1",
    "explanations": "",
    "dry_run": "",
    "force": "",
    "storcli": "on",
}


def options_from_form(form) -> Options:
    def checked(name: str) -> bool:
        return form.get(name) == "on"

    try:
        count = int(form.get("count", "1"))
        start = int(form.get("start", "1"))
    except ValueError as exc:
        raise OptionsError("quantidade e número inicial precisam ser números") from exc

    if form.get("mode") == "list":
        devices = parse_device_list(form.get("devices", ""))
    else:
        devices = sequential_devices(count, form.get("first", "sdb").strip())

    try:
        return Options(
            os=OS(form.get("os", "linux")),
            devices=devices,
            filesystem=Filesystem(form.get("fs", "ext4")),
            partition_table=PartitionTable(form.get("table", "gpt")),
            identification=Identification(form.get("ident", "uuid")),
            mount_prefix=form.get("mount_prefix", "/disk").strip(),
            label_prefix=form.get("label_prefix", "disk").strip(),
            start_index=start,
            explanations=checked("explanations"),
            dry_run=checked("dry_run"),
            force=checked("force"),
            storcli_check=checked("storcli"),
        ).validate()
    except ValueError as exc:
        if isinstance(exc, OptionsError):
            raise
        raise OptionsError(f"opção inválida: {exc}") from exc


def create_app() -> Flask:
    app = Flask(__name__)

    @app.route("/", methods=["GET", "POST"])
    def index():
        form = dict(DEFAULTS)
        script = error = None
        if request.method == "POST":
            form = {k: request.form.get(k, "") for k in DEFAULTS}
            try:
                opts = options_from_form(request.form)
                if request.form.get("action") == "download" and opts.os is OS.LINUX:
                    body = generate(opts, paste=False)
                    return Response(
                        body,
                        mimetype="text/x-shellscript",
                        headers={"Content-Disposition": "attachment; filename=mdc.sh"},
                    )
                script = generate(opts, paste=True)
            except OptionsError as exc:
                error = str(exc)
        return render_template(
            "index.html",
            form=form,
            script=script,
            error=error,
            version=__version__,
            counts=range(1, 36),
        )

    return app


if __name__ == "__main__":
    create_app().run(debug=False)
