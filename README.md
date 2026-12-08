# MDC 2.0: Manual Drive Configuration (Python)

Gera um script para **particionar, formatar e montar todos os discos/arrays secundários** de um servidor Linux de uma vez. Você escolhe as opções (na web ou na linha de comando), copia o script e cola no prompt do servidor.

Esta é a versão em Python da antiga página PHP. A lógica de geração do script foi reescrita a partir do `index.php` original.

## Instalação

```bash
cd mdc-python
pip install -e ".[web]"        # CLI + interface web (Flask)
# ou só a CLI, sem dependências:
pip install -e .
```

Requer Python 3.9+. A interface web usa Flask; a CLI não tem dependências.

## Uso

### Interface web (equivalente à página antiga)

```bash
mdc web                        # abre em http://127.0.0.1:5000
mdc web --host 0.0.0.0 --port 8080
```

Escolha o SO, o sistema de arquivos, quantos discos (ou uma lista própria), UUID/Label e clique em **Gerar script**. O botão **Copiar** copia o bloco inteiro; **Baixar como mdc.sh** baixa a versão em arquivo.

### Linha de comando

```bash
# 4 discos sequenciais (sdb..sde), ext4, fstab por UUID
mdc generate -n 4

# 12 discos começando em sdc, XFS, fstab por LABEL, com explicações
mdc generate -n 12 --first sdc --fs xfs --id label -e

# lista própria (NVMe), montando em /data/disk1, /data/disk2
mdc generate -d "nvme1n1 nvme2n1" --mount-prefix /data/disk

# só para conferir, sem alterar nada no servidor
mdc generate -n 4 --dry-run

# salvar como arquivo executável (bash mdc.sh) em vez do formato "colar no prompt"
mdc generate -n 4 --file -o mdc.sh
```

`mdc generate --help` mostra todas as opções.

| Opção | Valores | Padrão |
|---|---|---|
| `--os` | `linux`, `windows` (só verificação, como na versão PHP) | `linux` |
| `-n/--count` + `--first` | quantidade + primeiro disco | `1`, `sdb` |
| `-d/--devices` | lista: `"sdb sdc nvme1n1"` | — |
| `--fs` | `ext4`, `ext3`, `xfs`, `vfat` (FAT32) | `ext4` |
| `--table` | `gpt`, `msdos`, `auto` (MBR < 2 TiB, GPT acima) | `gpt` |
| `--id` | `uuid`, `label` | `uuid` |
| `--mount-prefix` / `--label-prefix` / `--start` | `/disk` + `disk` + `1` → `/disk1` com rótulo `disk1` | |
| `-e/--explanations` | comentários explicando cada passo | desligado |
| `--dry-run` | o script só mostra os comandos | desligado |
| `--force` | permite apagar discos que já têm partições/dados | desligado |
| `--no-storcli` | não consulta a controladora MegaRAID | consulta |

## O que o script gerado faz

1. Verifica se está rodando como root e se os comandos necessários existem. Se houver `storcli64`, mostra o estado da RAID.
2. **Checagens de segurança em cada disco.** Aborta se o disco:
   - não existe ou não é um disco inteiro;
   - ou uma partição dele está montado ou é swap;
   - é usado por LVM, RAID de software (md) ou criptografia;
   - já tem partições ou sistema de arquivos (a menos que o script tenha sido gerado com `--force`);
   - tem um ponto de montagem que já existe com conteúdo ou já está no `/etc/fstab`;
   - tem mais de 2 TiB e a tabela escolhida é MBR.
3. Mostra um resumo (disco, tamanho, modelo, destino) e só continua se você digitar **FORMATAR**.
4. Faz backup do `/etc/fstab` em `/etc/fstab.mdc-<data>-<pid>.bak`.
5. Para cada disco: cria a tabela de partições e uma partição que ocupa o disco inteiro, roda `mkfs` com rótulo, cria o diretório e adiciona a linha no fstab com `defaults,nofail`.
6. Monta cada disco e mostra o `df -hT`.

Se algo falhar, o script para na hora e mostra o comando para restaurar o fstab. No formato "colar no prompt", o corpo roda num `bash` separado (heredoc), então um erro encerra só o script, não a sua sessão SSH.

## Bugs da versão PHP corrigidos

- **Linha do fstab errada nos dois modos.** No modo UUID, o campo do ponto de montagem recebia o dispositivo (`/dev/sdb`). No modo Label, a linha saía como `LABEL= /disk1 /dev/sdb1 ext4`. Nos dois casos o `mount -a` falhava ou montava no lugar errado.
- **Rótulo no modo UUID sem explicações:** usava a letra do disco (`/diskb`) em vez do número.
- **`mkfs.fat32` não existe.** O comando correto é `mkfs.vfat -F 32`, com rótulo de até 11 caracteres.
- **Sequência de discos depois do `sdz`:** ia direto para `sdab` e pulava `sdaa`.
- **Rótulos com `/`** (`-L /disk1`) foram trocados por `disk1`.
- **Coluna `dump` = 1 e fsck = 2 no XFS:** agora fica `0 2` para ext e `0 0` para XFS.
- **Sem `nofail`:** se um disco sumisse, o servidor podia travar no boot.
- **Sem checagem antes de formatar:** dava para apagar um disco montado ou o disco do sistema.
- **Backup do fstab só no modo com explicações:** agora é sempre feito.
- **`mount -a` repetido** a cada disco.
- **Sem espera pela partição** depois do `parted`: agora roda `partprobe` + `udevadm settle` e espera o dispositivo aparecer.
- **Sem suporte a NVMe** (`nvme1n1p1`).

## Testes

```bash
pip install -e ".[test]"
pytest
```

Os testes validam nomes de disco, o conteúdo do script, a sintaxe (`bash -n` e `shellcheck`, se estiver instalado), a CLI e a interface web.

O script também foi executado de verdade em discos loop durante o desenvolvimento, com estes casos:
- ext4/UUID, XFS/LABEL e ext3 com tabela automática;
- recusa de disco montado, recusa de disco com dados sem `--force`, e o modo `--force`;
- recusa de MBR em disco de 3 TiB;
- cancelamento da confirmação;
- remontagem via `mount -a`.

## Estrutura

```
mdc/
  options.py               opções, validação, nomes de disco
  generator.py             monta o script (Linux e Windows)
  templates/linux.sh.tmpl  corpo do script bash (linhas "#?" = explicações)
  templates/index.html     interface web
  cli.py                   linha de comando
  web.py                   app Flask
tests/test_mdc.py
```

> ⚠️ Teste sempre numa máquina descartável antes de usar em produção, e confira o resumo antes de digitar FORMATAR.
