<p align="center">
  <a href="https://github.com/Gruver87/dup-blackbox">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-blackbox.png" alt="dup-blackbox — Local MCP Flight Recorder" width="880" />
  </a>
</p>

# DUP BlackBox

[![CI](https://github.com/Gruver87/dup-blackbox/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-blackbox/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dup-blackbox.svg)](https://pypi.org/project/dup-blackbox/)
[![Glama](https://glama.ai/mcp/servers/Gruver87/dup-blackbox/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-blackbox)
[![Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-blackbox?utm_source=badge)

**Локальный flight recorder для MCP/agent-сессий: hash-цепь событий, seal, карта дыр и pack для офлайн-проверки. Без облака — журнал на диске.**

### Cinema (Presenter)

[![Watch BlackBox cinema EN](https://raw.githubusercontent.com/Gruver87/dup-presenter/main/docs/media/dup-blackbox-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-blackbox-cinema/dup-blackbox-cinema-en.mp4)

Flagship trailer (EN, 1080p) — [`dup-presenter`](https://github.com/Gruver87/dup-presenter) · [**`media-dup-blackbox-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema).  
**Honesty:** trailer ≠ PASS ≠ soak ≠ authentic.

## Что делает

- Пишет append-only журнал вызовов инструментов (`mcp.tools.call` / `result`).
- Закрывает и **seal**-ит сессию (дайджесты наблюдаемых байт).
- Строит **hole map** — что журнал всё ещё не доказывает.
- **verify** сверяет дайджесты; **pack** собирает `.bbpack.zip` для получателя.

## Установка

```bash
pip install dup-blackbox
# или без постоянной установки:
uvx --from dup-blackbox dup-blackbox-mcp
```

## Быстрый старт

```bash
blackbox init --label demo
# …запись tool call/result…
blackbox seal --session <path> --pack
blackbox holes --session <path>
blackbox verify --session <path>
```

Консоль (localhost): `blackbox ui` → http://127.0.0.1:8765/

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

Новичкам: [`docs/START_HERE.md`](docs/START_HERE.md) · UI: [`docs/CONSOLE.md`](docs/CONSOLE.md).

## MCP (Cursor / Claude)

По умолчанию `--profile core` (**7** инструментов). Полный каталог — `--profile full` (~49).

| Tool | Зачем |
|------|--------|
| `blackbox_init` | Новая sibling-сессия |
| `blackbox_tool` | Запись call/result |
| `blackbox_close` | Закрыть журнал |
| `blackbox_seal` | Seal дайджестов (+ optional pack) |
| `blackbox_holes` | Карта остаточных дыр |
| `blackbox_verify` | Сверка дайджестов |
| `blackbox_pack` | `.bbpack.zip` после seal+verify |

```json
{
  "mcpServers": {
    "dup-blackbox": {
      "command": "dup-blackbox-mcp",
      "args": ["--profile", "core", "--policy", "default"]
    }
  }
}
```

Пример: [`examples/cursor-mcp.json`](examples/cursor-mcp.json). Матрица и soft-policy: [`docs/MCP.md`](docs/MCP.md).

Проверка без Cursor: `dup-blackbox-mcp --selftest`.

## Ключевые CLI-команды

| Команда | Что делает |
|---------|------------|
| `blackbox init` | Создать сессию |
| `blackbox tool` | Записать call/result |
| `blackbox close` | Закрыть сессию |
| `blackbox seal` | Seal (+ `--pack`) |
| `blackbox holes` | Hole map |
| `blackbox verify` | Сверить дайджесты |
| `blackbox pack` | `.bbpack.zip` |
| `blackbox ui` | Honesty Console |
| `dup-blackbox-mcp` | MCP stdio |

Полный CLI: [`docs/CLI_MAP.md`](docs/CLI_MAP.md).

## Документация

| Doc | Topic |
|-----|--------|
| [`docs/START_HERE.md`](docs/START_HERE.md) | Первый сеанс |
| [`docs/MCP.md`](docs/MCP.md) | MCP core/full |
| [`docs/CLI_MAP.md`](docs/CLI_MAP.md) | CLI |
| [`docs/CONSOLE.md`](docs/CONSOLE.md) | UI |
| [`docs/RELEASE_HONESTY.md`](docs/RELEASE_HONESTY.md) | Tag `v*` / OIDC |

## License

MIT — [`LICENSE`](LICENSE). Cite: [`CITATION.cff`](CITATION.cff).

Author: **Uladzimir Dabranski (D.U.P.)** · Org: **DUP Labs**
