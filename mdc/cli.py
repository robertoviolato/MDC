"""Linha de comando: `mdc generate ...` e `mdc web`."""

from __future__ import annotations

import argparse
import sys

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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mdc",
        description="MDC - gera scripts para formatar e montar discos secundários.",
    )
    p.add_argument("--version", action="version", version=f"mdc {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate", help="gera o script e imprime na tela (ou salva com -o)")
    g.add_argument("--os", choices=[o.value for o in OS], default="linux")
    disks = g.add_mutually_exclusive_group()
    disks.add_argument("-n", "--count", type=int, help="quantidade de discos secundários (padrão 1)")
    disks.add_argument("-d", "--devices", help="lista de discos, ex.: 'sdb sdc nvme1n1'")
    g.add_argument("--first", default="sdb", help="primeiro disco quando usar --count (padrão sdb)")
    g.add_argument("--fs", choices=[f.value for f in Filesystem], default="ext4",
                   help="sistema de arquivos (vfat = FAT32)")
    g.add_argument("--table", choices=[t.value for t in PartitionTable], default="gpt",
                   help="tabela de partições; auto = msdos abaixo de 2 TiB, gpt acima")
    g.add_argument("--id", dest="ident", choices=[i.value for i in Identification], default="uuid",
                   help="como o fstab identifica o disco")
    g.add_argument("--mount-prefix", default="/disk", help="prefixo de montagem (padrão /disk -> /disk1, /disk2...)")
    g.add_argument("--label-prefix", default="disk", help="prefixo dos rótulos (padrão disk -> disk1, disk2...)")
    g.add_argument("--start", type=int, default=1, help="número do primeiro disco (padrão 1)")
    g.add_argument("-e", "--explanations", action="store_true", help="inclui comentários explicando cada passo")
    g.add_argument("--dry-run", action="store_true", help="o script só mostra os comandos, sem alterar nada")
    g.add_argument("--force", action="store_true",
                   help="permite apagar discos que já tenham partições/dados")
    g.add_argument("--no-storcli", action="store_true", help="não consulta a controladora MegaRAID")
    g.add_argument("--file", action="store_true",
                   help="gera um arquivo .sh (com shebang) em vez do formato para colar no prompt")
    g.add_argument("-o", "--output", help="salva em um arquivo em vez de imprimir")

    w = sub.add_parser("web", help="abre a interface web (Flask)")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=5000)
    return p


def options_from_args(a: argparse.Namespace) -> Options:
    if a.devices:
        devices = parse_device_list(a.devices)
    else:
        devices = sequential_devices(a.count or 1, a.first)
    return Options(
        os=OS(a.os),
        devices=devices,
        filesystem=Filesystem(a.fs),
        partition_table=PartitionTable(a.table),
        identification=Identification(a.ident),
        mount_prefix=a.mount_prefix,
        label_prefix=a.label_prefix,
        start_index=a.start,
        explanations=a.explanations,
        dry_run=a.dry_run,
        force=a.force,
        storcli_check=not a.no_storcli,
    ).validate()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "web":
        from .web import create_app

        create_app().run(host=args.host, port=args.port)
        return 0

    try:
        opts = options_from_args(args)
        script = generate(opts, paste=not args.file)
    except OptionsError as exc:
        print(f"mdc: {exc}", file=sys.stderr)
        return 2

    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(script)
        print(f"script salvo em {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(script)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
