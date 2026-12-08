"""Opções do gerador e validação."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class OS(str, Enum):
    LINUX = "linux"
    WINDOWS = "windows"


class Filesystem(str, Enum):
    EXT4 = "ext4"
    EXT3 = "ext3"
    XFS = "xfs"
    VFAT = "vfat"  # FAT32


class PartitionTable(str, Enum):
    GPT = "gpt"
    MSDOS = "msdos"
    AUTO = "auto"  # msdos abaixo de 2 TiB, gpt acima (comportamento da versão PHP)


class Identification(str, Enum):
    UUID = "uuid"
    LABEL = "label"


# Tamanho máximo do rótulo (label) aceito por cada sistema de arquivos.
LABEL_MAX_LEN = {
    Filesystem.EXT4: 16,
    Filesystem.EXT3: 16,
    Filesystem.XFS: 12,
    Filesystem.VFAT: 11,
}

DEVICE_RE = re.compile(r"^(?:(?:sd|vd|xvd|hd)[a-z]{1,3}|nvme\d+n\d+)$")
MOUNT_PREFIX_RE = re.compile(r"^/[A-Za-z0-9._/-]*[A-Za-z0-9._-]$")
LABEL_PREFIX_RE = re.compile(r"^[A-Za-z0-9_-]{1,12}$")

MAX_DISKS = 100


class OptionsError(ValueError):
    """Opção inválida informada pelo usuário."""


def letters_for(index: int) -> str:
    """0 -> 'a', 25 -> 'z', 26 -> 'aa', 27 -> 'ab' (mesma regra do kernel para sdX)."""
    if index < 0:
        raise ValueError("index must be >= 0")
    out = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(ord("a") + rem) + out
    return out


def index_for(letters: str) -> int:
    """Inverso de letters_for: 'a' -> 0, 'aa' -> 26."""
    if not re.fullmatch(r"[a-z]{1,3}", letters):
        raise OptionsError(f"letra de disco inválida: {letters!r}")
    value = 0
    for ch in letters:
        value = value * 26 + (ord(ch) - ord("a") + 1)
    return value - 1


def sequential_devices(count: int, first: str = "sdb") -> list[str]:
    """Gera nomes sequenciais a partir de um disco inicial, ex.: sdb, sdc, ..., sdz, sdaa."""
    m = re.fullmatch(r"(sd|vd|xvd|hd)([a-z]{1,3})", first)
    if not m:
        raise OptionsError(
            f"disco inicial inválido: {first!r} (use algo como sdb ou vdb; "
            "para NVMe informe a lista de discos)"
        )
    if not 1 <= count <= MAX_DISKS:
        raise OptionsError(f"quantidade de discos deve estar entre 1 e {MAX_DISKS}")
    prefix, letters = m.groups()
    start = index_for(letters)
    return [f"{prefix}{letters_for(start + i)}" for i in range(count)]


def parse_device_list(text: str) -> list[str]:
    """Aceita 'sdb sdc', 'sdb,sdc' ou '/dev/sdb /dev/sdc'."""
    items = [p for p in re.split(r"[\s,;]+", text.strip()) if p]
    return [p.removeprefix("/dev/") for p in items]


@dataclass
class Options:
    os: OS = OS.LINUX
    devices: list[str] = field(default_factory=lambda: ["sdb"])
    filesystem: Filesystem = Filesystem.EXT4
    partition_table: PartitionTable = PartitionTable.GPT
    identification: Identification = Identification.UUID
    mount_prefix: str = "/disk"
    label_prefix: str = "disk"
    start_index: int = 1
    explanations: bool = False
    dry_run: bool = False
    force: bool = False  # apaga discos que já tenham partições/assinaturas
    storcli_check: bool = True

    def validate(self) -> "Options":
        if self.os is OS.WINDOWS:
            return self

        if not self.devices:
            raise OptionsError("informe ao menos um disco")
        if len(self.devices) > MAX_DISKS:
            raise OptionsError(f"no máximo {MAX_DISKS} discos por script")
        for dev in self.devices:
            if not DEVICE_RE.fullmatch(dev):
                raise OptionsError(
                    f"nome de disco inválido: {dev!r} (exemplos válidos: sdb, vdc, sdaa, nvme1n1)"
                )
        if len(set(self.devices)) != len(self.devices):
            raise OptionsError("a lista de discos tem nomes repetidos")

        if not MOUNT_PREFIX_RE.fullmatch(self.mount_prefix) or "//" in self.mount_prefix:
            raise OptionsError(
                f"prefixo de montagem inválido: {self.mount_prefix!r} (ex.: /disk ou /data/disk)"
            )
        if ".." in self.mount_prefix.split("/"):
            raise OptionsError("o prefixo de montagem não pode conter '..'")

        if not LABEL_PREFIX_RE.fullmatch(self.label_prefix):
            raise OptionsError(
                "prefixo do rótulo deve ter só letras, números, '-' ou '_' (até 12 caracteres)"
            )
        if self.start_index < 0:
            raise OptionsError("o número inicial deve ser >= 0")

        longest = len(self.label_prefix) + len(str(self.start_index + len(self.devices) - 1))
        limit = LABEL_MAX_LEN[self.filesystem]
        if longest > limit:
            raise OptionsError(
                f"rótulo muito longo para {self.filesystem.value}: "
                f"máximo {limit} caracteres (ex.: '{self.label_prefix}{self.start_index}')"
            )
        return self

    @property
    def mount_points(self) -> list[str]:
        return [f"{self.mount_prefix}{self.start_index + i}" for i in range(len(self.devices))]
