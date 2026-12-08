import shutil
import subprocess

import pytest

from mdc.cli import main
from mdc.generator import generate, generate_linux
from mdc.options import (
    OS,
    Filesystem,
    Identification,
    Options,
    OptionsError,
    letters_for,
    parse_device_list,
    sequential_devices,
)


# ---------- nomes de disco ----------

def test_letters_follow_kernel_order():
    assert [letters_for(i) for i in (0, 1, 25, 26, 27, 51, 52)] == ["a", "b", "z", "aa", "ab", "az", "ba"]


def test_sequential_devices_wraps_after_z():
    devs = sequential_devices(27, "sdb")
    assert devs[0] == "sdb"
    assert devs[24] == "sdz"
    assert devs[25] == "sdaa"  # a versão PHP pulava direto para 'sdab'
    assert devs[26] == "sdab"


def test_parse_device_list_accepts_dev_prefix_and_commas():
    assert parse_device_list("/dev/sdb, sdc;nvme1n1") == ["sdb", "sdc", "nvme1n1"]


# ---------- validação ----------

@pytest.mark.parametrize("bad", ["sda1", "../etc", "sdb;rm -rf /", "nvme0n1p1", "SDB"])
def test_rejects_bad_device_names(bad):
    with pytest.raises(OptionsError):
        Options(devices=[bad]).validate()


def test_rejects_duplicates():
    with pytest.raises(OptionsError):
        Options(devices=["sdb", "sdb"]).validate()


@pytest.mark.parametrize("prefix", ["disk", "/", "/data/../etc", "/a b", "/disk/", "/x;y"])
def test_rejects_bad_mount_prefix(prefix):
    with pytest.raises(OptionsError):
        Options(mount_prefix=prefix).validate()


def test_label_length_per_filesystem():
    Options(devices=["sdb"], filesystem=Filesystem.EXT4, label_prefix="longlabel123").validate()
    with pytest.raises(OptionsError):
        Options(devices=["sdb"], filesystem=Filesystem.VFAT, label_prefix="longlabel123").validate()


# ---------- conteúdo do script ----------

def test_paste_format_wraps_in_heredoc():
    s = generate(Options(devices=["sdb", "sdc"]))
    assert "bash <<'MDC_EOF'" in s
    assert s.rstrip().endswith("MDC_EOF")
    assert "DISKS=(sdb sdc)" in s


def test_file_format_has_shebang():
    s = generate_linux(Options(devices=["sdb"]), paste=False)
    assert s.startswith("#!/usr/bin/env bash")
    assert "MDC_EOF" not in s


def test_explanations_toggle_comments():
    plain = generate(Options(devices=["sdb"]))
    explained = generate(Options(devices=["sdb"], explanations=True))
    assert "#?" not in plain and "#?" not in explained
    assert "COMO ESTE SCRIPT FUNCIONA" in explained
    assert "COMO ESTE SCRIPT FUNCIONA" not in plain


def test_options_land_in_script():
    s = generate(
        Options(
            devices=["sdb"],
            filesystem=Filesystem.XFS,
            identification=Identification.LABEL,
            mount_prefix="/data/disk",
            start_index=3,
            dry_run=True,
            force=True,
        )
    )
    for expected in ("FS=xfs", "IDMODE=label", "MOUNT_PREFIX=/data/disk", "START_INDEX=3", "DRY_RUN=1", "FORCE=1"):
        assert expected in s


def test_windows_is_check_only():
    s = generate(Options(os=OS.WINDOWS))
    assert "storcli64 /c0 /vall show" in s
    assert "parted" not in s and "mkfs" not in s


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash ausente")
@pytest.mark.parametrize("fs", list(Filesystem))
@pytest.mark.parametrize("explanations", [False, True])
def test_generated_script_is_valid_bash(tmp_path, fs, explanations):
    p = tmp_path / "s.sh"
    p.write_text(generate_linux(Options(devices=["sdb", "sdc"], filesystem=fs, explanations=explanations), paste=False))
    subprocess.run(["bash", "-n", str(p)], check=True)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", "-s", "bash", str(p)], check=True)


# ---------- CLI ----------

def test_cli_generate(capsys):
    assert main(["generate", "-n", "2", "--fs", "xfs"]) == 0
    out = capsys.readouterr().out
    assert "DISKS=(sdb sdc)" in out


def test_cli_error_exit_code(capsys):
    assert main(["generate", "-d", "sda1"]) == 2
    assert "inválido" in capsys.readouterr().err


# ---------- web ----------

def test_web_form_generates_script():
    flask = pytest.importorskip("flask")  # noqa: F841
    from mdc.web import create_app

    client = create_app().test_client()
    assert client.get("/").status_code == 200
    r = client.post("/", data={"os": "linux", "mode": "count", "count": "3", "first": "sdb",
                               "fs": "ext4", "table": "gpt", "ident": "uuid",
                               "mount_prefix": "/disk", "label_prefix": "disk", "start": "1",
                               "storcli": "on", "action": "show"})
    html = r.get_data(as_text=True)
    assert "DISKS=(sdb sdc sdd)" in html
    assert "bash &lt;&lt;&#39;MDC_EOF&#39;" in html  # escapado no HTML


def test_web_download_and_error():
    pytest.importorskip("flask")
    from mdc.web import create_app

    client = create_app().test_client()
    base = {"os": "linux", "mode": "list", "devices": "sdb nvme1n1", "fs": "ext4", "table": "gpt",
            "ident": "label", "mount_prefix": "/disk", "label_prefix": "disk", "start": "1"}
    r = client.post("/", data={**base, "action": "download"})
    assert r.headers["Content-Disposition"].endswith("mdc.sh")
    assert r.get_data(as_text=True).startswith("#!/usr/bin/env bash")
    r = client.post("/", data={**base, "devices": "sda1", "action": "show"})
    assert "nome de disco inválido" in r.get_data(as_text=True)
