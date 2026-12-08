"""Geração dos scripts a partir das opções escolhidas."""

from __future__ import annotations

import shlex
from datetime import datetime
from importlib import resources

from . import __version__
from .options import OS, Identification, Options

HEREDOC_TAG = "MDC_EOF"


def _template() -> str:
    return resources.files("mdc").joinpath("templates/linux.sh.tmpl").read_text(encoding="utf-8")


def _apply_explanations(text: str, explanations: bool) -> str:
    """Linhas que começam com '#?' são explicações: entram só no modo explicado."""
    out = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#?"):
            if explanations:
                indent = line[: len(line) - len(stripped)]
                out.append(indent + stripped[2:])
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def _header(opts: Options) -> list[str]:
    disks = " ".join(opts.devices)
    ident = "UUID" if opts.identification is Identification.UUID else "LABEL"
    mps = opts.mount_points
    mount_range = mps[0] if len(mps) == 1 else f"{mps[0]} .. {mps[-1]}"
    lines = [
        f"# MDC (Manual Drive Configuration) v{__version__} - gerado em {datetime.now():%Y-%m-%d %H:%M}",
        f"# Discos ({len(opts.devices)}): {disks}",
        f"# Sistema de arquivos: {opts.filesystem.value} | Tabela: {opts.partition_table.value}"
        f" | fstab por: {ident} | Montagem: {mount_range}",
    ]
    flags = []
    if opts.dry_run:
        flags.append("DRY-RUN (só mostra os comandos)")
    if opts.force:
        flags.append("FORÇAR (apaga discos que já tenham dados)")
    if flags:
        lines.append("# Modo: " + ", ".join(flags))
    lines.append("# ATENÇÃO: confira os discos antes de confirmar. Os discos listados serão apagados.")
    return lines


def render_linux_body(opts: Options) -> str:
    values = {
        "@@DISKS@@": " ".join(shlex.quote(d) for d in opts.devices),
        "@@FS@@": shlex.quote(opts.filesystem.value),
        "@@PTABLE@@": shlex.quote(opts.partition_table.value),
        "@@IDMODE@@": shlex.quote(opts.identification.value),
        "@@MOUNT_PREFIX@@": shlex.quote(opts.mount_prefix),
        "@@LABEL_PREFIX@@": shlex.quote(opts.label_prefix),
        "@@START_INDEX@@": str(int(opts.start_index)),
        "@@DRY_RUN@@": "1" if opts.dry_run else "0",
        "@@FORCE@@": "1" if opts.force else "0",
        "@@STORCLI_CHECK@@": "1" if opts.storcli_check else "0",
    }
    text = _template()
    for key, value in values.items():
        text = text.replace(key, value)
    if "@@" in text:
        raise RuntimeError("placeholder não substituído no template")
    if HEREDOC_TAG in text:
        raise RuntimeError("o template não pode conter o marcador do heredoc")
    return _apply_explanations(text, opts.explanations)


def generate_linux(opts: Options, paste: bool = True) -> str:
    """Gera o script Linux.

    paste=True: pronto para colar no prompt. O corpo roda em um processo bash
    separado (heredoc), então um erro encerra só o script, não a sua sessão SSH.
    paste=False: arquivo .sh para executar com `bash mdc.sh`.
    """
    opts.validate()
    body = render_linux_body(opts)
    header = "\n".join(_header(opts))
    if paste:
        return f"{header}\nbash <<'{HEREDOC_TAG}'\n{body}{HEREDOC_TAG}\n"
    return f"#!/usr/bin/env bash\n{header}\n{body}"


def generate_windows(opts: Options) -> str:
    """Windows: o sistema já configura os discos; aqui só conferimos (mesma regra da versão PHP)."""
    lines = [
        f"REM MDC v{__version__} - verificação de discos no Windows",
        "REM 1) Confira se a controladora RAID terminou de criar/inicializar os arrays:",
        r'cd "C:\Program Files (x86)\MegaRAID Storage Manager"',
        "storcli64 /c0 /vall show",
        'storcli64 /c0 /vall show all | findstr -i "Properties Active"',
        "storcli64 /c0 /eall /sall show",
        "",
        "REM 2) Confira os discos no Windows (PowerShell):",
        "REM    Get-Disk | Sort-Object Number | Format-Table Number, FriendlyName, PartitionStyle, OperationalStatus, @{n='Size(GB)';e={[math]::Round($_.Size/1GB)}}",
        "REM    ou abra o Gerenciamento de Disco: Win+R -> diskmgmt.msc",
        "",
        "REM 3) Se todos os arrays aparecem com o tamanho certo (NTFS), marque como",
        'REM    "Manual Drive Configuration Complete". Se algo estiver errado, escale o caso.',
    ]
    if opts.explanations:
        lines.insert(
            1,
            "REM No Windows os discos secundários normalmente já vêm configurados; "
            "o trabalho é só verificar.",
        )
    return "\n".join(lines) + "\n"


def generate(opts: Options, paste: bool = True) -> str:
    if opts.os is OS.WINDOWS:
        return generate_windows(opts)
    return generate_linux(opts, paste=paste)
