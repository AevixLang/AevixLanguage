# Установка Aevix

[English](../install.md) · [Версионные справочники](../language/README.ru.md)

После публикации [файлов v0.18.0](https://github.com/AevixLang/AevixLanguage/releases/tag/v0.18.0)
команда ниже устанавливает именно Aevix 0.18.0. Версия
[0.17.0](../install.md#aevix-0170-signed-component-installation) доступна отдельно.
Для сборки исходников см. [руководство](../../README.md#getting-started).

В macOS ARM64 нужен SDK Apple и системный линковщик; для Ubuntu 24.04 x86-64
нужны системный линковщик и заголовки libc. Пакет доставляет LLVM/Clang, а не SDK.

Команда проверяет контрольную сумму скрипта перед запуском. Установщик затем проверяет подписи и контрольные суммы пакетов.

```sh
(
  set -eu
  base=https://github.com/AevixLang/AevixLanguage/releases/download/v0.18.0
  temp=$(mktemp -d)
  trap 'rm -rf "$temp"' EXIT
  curl -fsSL --proto '=https' --proto-redir '=https' "$base/install-aevix.sh" -o "$temp/install.sh"
  curl -fsSL --proto '=https' --proto-redir '=https' "$base/install-aevix.sh.sha256" -o "$temp/sha256"
  read -r expected name < "$temp/sha256"
  test "$name" = install-aevix.sh
  printf '%s\n' "$expected" | LC_ALL=C grep -Eq '^[0-9a-f]{64}$'
  if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "$temp/install.sh")
  else
    actual=$(shasum -a 256 "$temp/install.sh")
  fi
  test "${actual%% *}" = "$expected" || { echo 'Aevix installer checksum mismatch' >&2; exit 1; }
  sh "$temp/install.sh" --user
)
```

Путь личной установки: `~/.local`. Добавьте `~/.local/bin` в PATH, затем
запустите `aevix --version` и `aevix doctor`. Ключ `--system` ставит
инструментарий для всех пользователей. Подходящий проверенный пакет LLVM
используется повторно. Для офлайн-установки скачайте полный архив, нативный
установщик и подписанные метаданные из одной версии для своей платформы.

- [Архивы и скрипты прежних версий](../install.md)
- [Фиксация версии в проекте и откат](../toolchain-versioning.md)
