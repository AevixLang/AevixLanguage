# Typed JSON codecs

Generate a codec from public Aevix records without installing Python:

```sh
aevix json-codec --root Batch -o batch_codec.aev model.aev
```

The generated module contains the model records and the `decode` and
`encode` functions. Import those types from the generated module alone.
Without `-o` the command writes the complete module to stdout. With `-o`
it creates a new file without overwriting an existing file or link; remove
or move an old generated file before regenerating it.

Models support strings, booleans, `int` (signed 32-bit), `i64`,
same-file acyclic records and one-dimensional lists. Lists cannot contain
records with additional lists. Object fields are required; unknown or
duplicate fields are errors, including alternate JSON spellings of a key.
Numeric values cannot be implicitly truncated. Errors identify the failing
member or index (for example `$.orders[0].amount`) and, on input, a byte
offset. Existing Aevix epoch rules apply to decoded strings and slices.
An invalid decode has no valid payload; check `ok` before using `value`.

## По-русски

Команда генерирует один модуль с типами модели, `decode` и `encode`.
Подключайте именно этот модуль. Python не требуется. Без `-o` исходник
выводится в stdout; с `-o` создаётся новый файл, существующий не заменяется.
Обязательные поля, дубликаты, неверные типы и выход чисел за диапазон
проверяются. Ошибка указывает путь, например `$.orders[0].amount`, и
смещение в байтах для входных данных. Проверяйте `ok` и соблюдайте правила
эпох для строк и срезов.
