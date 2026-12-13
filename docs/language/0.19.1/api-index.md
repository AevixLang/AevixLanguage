# Standard library signatures in 0.19.1

[Back to the reference](README.md) · [Library contracts and builtins](stdlib.md)

Source tree: `38f92ef02a9dddf519fb990042052d0a75babd4f`.

This index records the module's non-underscore source declarations.
It does not grant foreign ABI or layout guarantees. Leading-underscore
helpers are implementation details and are omitted. Builtins do not
belong to any of these modules; see the library contract chapter for them.

## `std:algorithms`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/algorithms.aev)

Declared types: `PutStatus`, `Deque<T>`, `MinHeap<T>`.

```aev
pub func max_capacity(): int
pub func new_deque<T>(capacity: int): Deque<T>
pub func deque_len<T>(q: Deque<T>): int
pub func deque_capacity<T>(q: Deque<T>): int
pub func deque_push_back<T>(q: ref Deque<T>, value: T): PutStatus
pub func deque_push_front<T>(q: ref Deque<T>, value: T): PutStatus
pub func deque_front<T>(q: Deque<T>): Option<T>
pub func deque_back<T>(q: Deque<T>): Option<T>
pub func deque_pop_front<T>(q: ref Deque<T>): Option<T>
pub func deque_pop_back<T>(q: ref Deque<T>): Option<T>
pub func deque_clear<T>(q: ref Deque<T>): bool
pub func new_min_heap<T>(capacity: int): MinHeap<T>
pub func heap_len<T>(h: MinHeap<T>): int
pub func heap_capacity<T>(h: MinHeap<T>): int
pub func heap_push<T>(h: ref MinHeap<T>, value: T): PutStatus
pub func heap_peek<T>(h: MinHeap<T>): Option<T>
pub func heap_pop<T>(h: ref MinHeap<T>): Option<T>
pub func heap_clear<T>(h: ref MinHeap<T>): bool
pub func lower_bound<T>(items: T[], value: T): int
pub func upper_bound<T>(items: T[], value: T): int
pub func binary_find<T>(items: T[], value: T): Option<int>
pub func sort_in_place<T>(items: T[]): bool
```

## `std:archive`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/archive.aev)

Declared types: `RestoreCode`, `RestoreIssue`, `RestorePlan`, `NameCheck`.

```aev
pub func plan_tar_restore(input: string, maximum_members: int, maximum_nodes: int, maximum_bytes: i64): Result<RestorePlan, RestoreIssue>
pub func restore_tar(input: string, parent: string, new_name: string, maximum_members: int, maximum_nodes: int, maximum_bytes: i64): Result<RestorePlan, RestoreIssue>
pub func plan_zip_restore(input: string, maximum_members: int, maximum_nodes: int, maximum_bytes: i64): Result<RestorePlan, RestoreIssue>
pub func restore_zip(input: string, parent: string, new_name: string, maximum_members: int, maximum_nodes: int, maximum_bytes: i64): Result<RestorePlan, RestoreIssue>
```

## `std:args`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/args.aev)

Declared types: `CliArguments`, `CliSchema`, `CliBuffers`.

```aev
func parse_args(names: string[], takes_value: bool[]) : CliArguments
```

## `std:async_io`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/async_io.aev)

Declared types: `FifoChunk`.

```aev
func open_fifo(path: string): int
func wait_fifo(handle: int, timeout_ms: int): int
func read_fifo(handle: int, limit: int): FifoChunk
func close_fifo(handle: int): bool
func close_fifo_on_exit(handle: int)
```

## `std:binary`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/binary.aev)

Declared types: `ByteOrder`, `BinaryCode`, `BinaryIssue`, `VarUint`.

```aev
pub func read_u16(input: string, offset: int, order: ByteOrder): Result<u16, BinaryIssue>
pub func read_u32(input: string, offset: int, order: ByteOrder): Result<u32, BinaryIssue>
pub func read_u64(input: string, offset: int, order: ByteOrder): Result<u64, BinaryIssue>
pub func write_u16(value: u16, order: ByteOrder): string
pub func write_u32(value: u32, order: ByteOrder): string
pub func write_u64(value: u64, order: ByteOrder): string
pub func write_varuint(value: u64): string
pub func read_varuint(input: string, offset: int): Result<VarUint, BinaryIssue>
```

## `std:calendar`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/calendar.aev)

Declared types: `Date`, `DateError`.

```aev
pub func is_leap_year(year: int): bool
pub func days_in_month(year: int, month: int): int
pub func valid(value: Date): bool
pub func to_epoch_day(value: Date): Result<int, DateError>
pub func from_epoch_day(value: int): Result<Date, DateError>
pub func add_days(value: Date, count: int): Result<Date, DateError>
pub func parse_date(input: string): Result<Date, DateError>
pub func format_date(value: Date): Result<string, DateError>
```

## `std:codec`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/codec.aev)

Declared types: `CodecCode`, `CodecIssue`.

```aev
pub func max_decoded_bytes(): int
pub func hex_encode(input: string): Result<string, CodecIssue>
pub func hex_decode(input: string): Result<string, CodecIssue>
pub func base64_encode(input: string): Result<string, CodecIssue>
pub func base64_decode(input: string): Result<string, CodecIssue>
```

## `std:collections`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/collections.aev)

Declared types: `MapIntInt`, `MapStrInt`, `MapStrIntEntry`, `SetInt`, `SetStr`, `ListInt`, `ListIntEntry`, `ListStr`, `ListStrEntry`, `List<T>`, `StringMap<T>`, `OrderedSet<T>`.

```aev
func index_of_int(arr: int[], value: int) : int
func contains_int(arr: int[], value: int) : bool
func min_int(arr: int[]) : int
func max_int(arr: int[]) : int
func sort_int(arr: int[])
func reverse_int(arr: int[])
func sum_int(arr: int[]) : int
func map_int_int_new() : MapIntInt
func map_int_int_put(m: ref MapIntInt, key: int, val: int)
func map_int_int_set(m: ref MapIntInt, key: int, val: int)
func map_int_int_add(m: ref MapIntInt, key: int, val: int)
func map_int_int_insert(m: ref MapIntInt, key: int, val: int)
func map_int_int_get(m: MapIntInt, key: int) : int
func map_int_int_lookup(m: MapIntInt, key: int) : int
func map_int_int_find(m: MapIntInt, key: int) : int
func map_int_int_has(m: MapIntInt, key: int) : bool
func map_int_int_contains(m: MapIntInt, key: int) : bool
func map_int_int_contains_key(m: MapIntInt, key: int) : bool
func map_int_int_remove(m: ref MapIntInt, key: int)
func map_int_int_delete(m: ref MapIntInt, key: int)
func map_int_int_del(m: ref MapIntInt, key: int)
func map_int_int_erase(m: ref MapIntInt, key: int)
func map_int_int_clear(m: ref MapIntInt)
func map_int_int_size(m: MapIntInt) : int
func map_int_int_len(m: MapIntInt) : int
func map_int_int_count(m: MapIntInt) : int
func map_int_int_length(m: MapIntInt) : int
func map_int_int_keys(m: MapIntInt) : int[]
func map_int_int_values(m: MapIntInt) : int[]
func map_new_int_int() : MapIntInt
func new_map_int_int() : MapIntInt
func create_map_int_int() : MapIntInt
func map_str_int_new() : MapStrInt
func map_str_int_put(m: ref MapStrInt, key: string, val: int)
func map_str_int_set(m: ref MapStrInt, key: string, val: int)
func map_str_int_add(m: ref MapStrInt, key: string, val: int)
func map_str_int_insert(m: ref MapStrInt, key: string, val: int)
func map_str_int_find_entry(m: MapStrInt, key: string) : MapStrIntEntry
func map_str_int_get(m: MapStrInt, key: string) : int
func map_str_int_lookup(m: MapStrInt, key: string) : int
func map_str_int_find(m: MapStrInt, key: string) : int
func map_str_int_has(m: MapStrInt, key: string) : bool
func map_str_int_contains(m: MapStrInt, key: string) : bool
func map_str_int_contains_key(m: MapStrInt, key: string) : bool
func map_str_int_remove(m: ref MapStrInt, key: string)
func map_str_int_delete(m: ref MapStrInt, key: string)
func map_str_int_del(m: ref MapStrInt, key: string)
func map_str_int_erase(m: ref MapStrInt, key: string)
func map_str_int_clear(m: ref MapStrInt)
func map_str_int_size(m: MapStrInt) : int
func map_str_int_len(m: MapStrInt) : int
func map_str_int_count(m: MapStrInt) : int
func map_str_int_length(m: MapStrInt) : int
func map_str_int_keys(m: MapStrInt) : string[]
func map_str_int_values(m: MapStrInt) : int[]
func map_new_str_int() : MapStrInt
func new_map_str_int() : MapStrInt
func create_map_str_int() : MapStrInt
func set_int_new() : SetInt
func set_int_add(s: ref SetInt, value: int)
func set_int_insert(s: ref SetInt, value: int)
func set_int_contains(s: SetInt, value: int) : bool
func set_int_has(s: SetInt, value: int) : bool
func set_int_remove(s: ref SetInt, value: int)
func set_int_delete(s: ref SetInt, value: int)
func set_int_erase(s: ref SetInt, value: int)
func set_int_clear(s: ref SetInt)
func set_int_size(s: SetInt) : int
func set_int_len(s: SetInt) : int
func set_int_count(s: SetInt) : int
func set_int_length(s: SetInt) : int
func set_int_items(s: SetInt) : int[]
func set_int_to_array(s: SetInt) : int[]
func set_new_int() : SetInt
func new_set_int() : SetInt
func create_set_int() : SetInt
func set_str_new() : SetStr
func set_str_add(s: ref SetStr, value: string)
func set_str_insert(s: ref SetStr, value: string)
func set_str_contains(s: SetStr, value: string) : bool
func set_str_has(s: SetStr, value: string) : bool
func set_str_remove(s: ref SetStr, value: string)
func set_str_delete(s: ref SetStr, value: string)
func set_str_erase(s: ref SetStr, value: string)
func set_str_clear(s: ref SetStr)
func set_str_size(s: SetStr) : int
func set_str_len(s: SetStr) : int
func set_str_count(s: SetStr) : int
func set_str_length(s: SetStr) : int
func set_str_items(s: SetStr) : string[]
func set_str_to_array(s: SetStr) : string[]
func set_new_str() : SetStr
func new_set_str() : SetStr
func create_set_str() : SetStr
func list_int_new() : ListInt
func list_int_len(xs: ListInt) : int
func list_int_get(xs: ListInt, index: int) : ListIntEntry
func list_int_set(xs: ref ListInt, index: int, value: int) : bool
func list_int_push(xs: ref ListInt, value: int) : bool
func list_int_pop(xs: ref ListInt) : ListIntEntry
func list_int_clear(xs: ref ListInt) : bool
func list_int_sort(xs: ref ListInt) : bool
func list_str_new() : ListStr
func list_str_len(xs: ListStr) : int
func list_str_get(xs: ListStr, index: int) : ListStrEntry
func list_str_set(xs: ref ListStr, index: int, value: string) : bool
func list_str_push(xs: ref ListStr, value: string) : bool
func list_str_pop(xs: ref ListStr) : ListStrEntry
func list_str_clear(xs: ref ListStr) : bool
func list_str_sort(xs: ref ListStr) : bool
func new_list<T>(): List<T>
func list_len<T>(xs: List<T>): int
func list_get<T>(xs: List<T>, index: int): Option<T>
func list_set<T>(xs: ref List<T>, index: int, value: T): bool
func list_push<T>(xs: ref List<T>, value: T): bool
func list_pop<T>(xs: ref List<T>): Option<T>
func list_clear<T>(xs: ref List<T>): bool
func new_string_map<T>(): StringMap<T>
func string_map_len<T>(map: StringMap<T>): int
func string_map_get<T>(map: StringMap<T>, key: string): Option<T>
func string_map_set<T>(map: ref StringMap<T>, key: string, value: T): bool
func string_map_remove<T>(map: ref StringMap<T>, key: string): Option<T>
func string_map_clear<T>(map: ref StringMap<T>): bool
func new_ordered_set<T>(): OrderedSet<T>
func ordered_set_len<T>(set: OrderedSet<T>): int
func ordered_set_at<T>(set: OrderedSet<T>, index: int): Option<T>
func ordered_set_has<T>(set: OrderedSet<T>, value: T): bool
func ordered_set_insert<T>(set: ref OrderedSet<T>, value: T): bool
func ordered_set_remove<T>(set: ref OrderedSet<T>, value: T): bool
func ordered_set_clear<T>(set: ref OrderedSet<T>): bool
```

## `std:config`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/config.aev)

Declared types: `ConfigCode`, `ConfigIssue`, `ValueKind`, `Value`, `Entry`, `Config`, `ParsedValue`.

```aev
pub func max_bytes(): int
pub func max_entries(): int
pub func max_sections(): int
func space(s: string, from: int, end: int): int
func key_end(s: string, from: int, end: int): int
func key_code(ch: int): ConfigCode
func ended(s: string, i: int, end: int): bool
func err(code: ConfigCode, pos: int): Config
func value_err(code: ConfigCode, pos: int): Result<ParsedValue, ConfigIssue>
func escape_byte(ch: int): int
func read_text(s: string, start: int, end: int): Result<ParsedValue, ConfigIssue>
func read_integer(s: string, start: int, end: int): Result<ParsedValue, ConfigIssue>
func read_value(s: string, start: int, end: int): Result<ParsedValue, ConfigIssue>
pub func parse(s: string): Config
pub func get(config: Config, section: string, key: string): Option<Value>
```

## `std:csv`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/csv.aev)

Declared types: `CsvCode`, `CsvIssue`, `FieldScan`.

```aev
pub func max_bytes(): int
pub func max_fields(): int
func csv_scan(source: string, start: int): Result<FieldScan, CsvIssue>
func csv_decode(source: string, field: FieldScan): string
pub func read_record(source: string, offset: ref int): Result<Option<string []>, CsvIssue>
pub func write_record(fields: string []): Result<string, CsvIssue>
```

## `std:csv_stream`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/csv_stream.aev)

Declared types: `StreamCsvCode`, `StreamCsvIssue`, `Reader`.

```aev
pub func from_memory(bytes: string, chunk_bytes: int, record_bytes: int): Reader
pub func borrow_file(token: int, chunk_bytes: int, record_bytes: int): Reader
pub func next(state: ref Reader): Result<Option<string[]>, StreamCsvIssue>
```

## `std:datetime`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/datetime.aev)

Declared types: `Instant`, `UtcDateTime`, `TimeError`, `Offset`, `ClockError`, `FixedDateTime`.

```aev
pub func from_utc(value: UtcDateTime): Result<Instant, TimeError>
pub func to_utc(value: Instant): Result<UtcDateTime, TimeError>
pub func parse_rfc3339(input: string): Result<Instant, TimeError>
pub func format_rfc3339(value: Instant): Result<string, TimeError>
pub func now_utc(): Result<Instant, ClockError>
pub func from_fixed_offset(value: FixedDateTime): Result<Instant, TimeError>
pub func to_fixed_offset(value: Instant, offset_minutes: int): Result<FixedDateTime, TimeError>
```

## `std:dns`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/dns.aev)

Declared types: `DnsCode`, `Address`, `Lookup`.

```aev
pub func resolve(host: string, family: int, timeout_ms: int): Lookup
```

## `std:entropy`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/entropy.aev)

Declared types: `EntropyError`.

```aev
pub func max_bytes(): int
pub func bytes(count: int): Result<string, EntropyError>
```

## `std:errors`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/errors.aev)

Declared types: `ContextError<E>`.

```aev
pub func with_context<T,E>(actual: Result<T,E>, context: string): Result<T,ContextError<E>>
```

## `std:fs`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/fs.aev)

Declared types: `Kind`, `Error`, `Info`.

```aev
pub func max_path_bytes(): int
pub func inspect(path: string): Result<Info, Error>
pub func inspect_target(path: string): Result<Info, Error>
pub func temporary_directory(parent: string): Result<string, Error>
pub func remove_empty_directory(path: string): Result<bool, Error>
```

## `std:fs_walk`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/fs_walk.aev)

Declared types: `Error`, `Entries`, `Frontier`, `Pattern`, `Matcher`.

```aev
pub func max_depth(): int
pub func max_entries(): int
pub func max_pattern_bytes(): int
pub func max_match_steps(): int
pub func walk(root: string, depth: int, limit: int): Entries
pub func matches(pattern: string, relative: string): Result<bool, Error>
pub func glob(root: string, pattern: string, depth: int, limit: int): Entries
```

## `std:gzip`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/gzip.aev)

Declared types: `GzipError`.

```aev
pub func max_bytes(): int
pub func compress(data: string, output_limit: int): Result<string, GzipError>
pub func decompress(data: string, output_limit: int): Result<string, GzipError>
```

## `std:hash`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/hash.aev)

Declared types: `HashError`.

```aev
pub func max_data_bytes(): int
pub func max_key_bytes(): int
pub func sha256(data: string): Result<string, HashError>
pub func sha256_hex(data: string): Result<string, HashError>
pub func crc32(data: string): Result<string, HashError>
pub func crc32_hex(data: string): Result<string, HashError>
pub func hmac_sha256(key: string, data: string): Result<string, HashError>
pub func hmac_sha256_hex(key: string, data: string): Result<string, HashError>
```

## `std:hash_map`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/hash_map.aev)

Declared types: `MapError`, `MapWrite`, `Map<K: MapKey,V>`.

```aev
pub func new_map<K: MapKey,V>(): Map<K,V>
pub func map_len<K: MapKey,V>(map: Map<K,V>): Result<int, MapError>
pub func map_get<K: MapKey,V>(map: Map<K,V>, key: K): Result<Option<V>, MapError>
pub func map_put<K: MapKey,V>(map: ref Map<K,V>, key: K, value: V): Result<MapWrite, MapError>
pub func map_remove<K: MapKey,V>(map: ref Map<K,V>, key: K): Result<Option<V>, MapError>
pub func map_clear<K: MapKey,V>(map: ref Map<K,V>): Result<int, MapError>
```

## `std:http`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/http.aev)

Declared types: `HeadCode`, `HeadIssue`, `RequestHead`, `ConnectionOptions`, `FrameCode`, `FrameIssue`, `RequestFrame`, `ExchangeCode`, `ExchangeIssue`, `Request`, `Session`, `ReaderPhase`, `ReaderCode`, `ReaderIssue`, `PersistentReader`, `BufferedRequest`, `ExchangePhase`, `ResponseCode`, `ResponseIssue`, `ResponseCompletion`, `PersistentSession`.

```aev
pub func head_limit(): int
pub func max_body_limit(): int
pub func parse_request_head(input: string, body_limit: int): Result<RequestHead, HeadIssue>
pub func parse_request_frame(input: string, offset: int, body_limit: int, eof: bool): Result<RequestFrame, FrameIssue>
pub func borrow_tcp(token: int): Session
pub func read_request(session: Session, body_limit: int, timeout_ms: int): Result<Request, ExchangeIssue>
pub func response_head(status: int, content_type: string, body_length: int): Result<string, ExchangeIssue>
pub func write_response(session: Session, status: int, content_type: string, body: string, head_only: bool, timeout_ms: int): Result<bool, ExchangeIssue>
pub func borrow_persistent_tcp(session: Session, body_limit: int, idle_ms: int, request_ms: int, request_cap: int): PersistentReader
pub func read_next_request(reader: ref PersistentReader): Result<BufferedRequest, ReaderIssue>
pub func borrow_exchange_tcp(session: Session, body_limit: int, idle_ms: int, request_ms: int, request_cap: int): PersistentSession
pub func read_exchange_request(session: ref PersistentSession): Result<BufferedRequest, ReaderIssue>
pub func send_exchange_response(session: ref PersistentSession, status: int, content_type: string, body: string, force_close: bool, timeout_ms: int): Result<ResponseCompletion, ResponseIssue>
```

## `std:https`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/https.aev)

Declared types: `Method`, `HttpsCode`, `Response`.

```aev
pub func request_body_limit(): int
pub func request(method: Method, address: string, body: string, timeout_ms: int, body_limit: int): Result<Response, HttpsCode>
pub func request_with_ca_file(method: Method, address: string, ca_file: string, body: string, timeout_ms: int, body_limit: int): Result<Response, HttpsCode>
pub func get(address: string, timeout_ms: int, body_limit: int): Result<Response, HttpsCode>
pub func get_with_ca_file(address: string, ca_file: string, timeout_ms: int, body_limit: int): Result<Response, HttpsCode>
```

## `std:https_server`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/https_server.aev)

Declared types: `ExchangeCode`, `ExchangeIssue`, `Request`, `Session`.

```aev
pub func borrow_tls(token: int): Session
pub func read_request(session: Session, body_limit: int, timeout_ms: int): Result<Request, ExchangeIssue>
pub func write_response(session: Session, status: int, content_type: string, body: string, head_only: bool, timeout_ms: int): Result<bool, ExchangeIssue>
```

## `std:io`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/io.aev)

Declared types: `FsOpenResult`, `FsReadResult`, `FsKind`, `FsOperation`, `FsError`, `ReadOutcome`, `InputFile`, `InputDirectory`, `AtomicOutput`.

```aev
func read_file(path: string) : string
func write_file(path: string, data: string) : bool
func read_line() : string
func read_all() : string
func print_line(args: string[])
func print_lines(lines: string[])
func open_input(path: string) : FsOpenResult
func open_directory(path: string, max_entries: int) : FsOpenResult
func read_file_bounded(path: string, max_bytes: int): FsReadResult
func read_stdin_bounded(max_bytes: int): FsReadResult
func open_input_result(path: string): Result<int,FsError>
func open_directory_result(path: string, max_entries: int): Result<int,FsError>
func read_file_result(path: string, max_bytes: int): Result<string,FsError>
func read_chunk_result(handle: int, max_bytes: int): ReadOutcome
func read_line_result(handle: int, max_bytes: int): ReadOutcome
func next_entry_result(handle: int): ReadOutcome
func replace_file_result(path: string, bytes: string): Result<bool,FsError>
func open_file_input(path: string): Result<InputFile,FsError>
func open_directory_input(path: string, max_entries: int): Result<InputDirectory,FsError>
func read_file_chunk(input: InputFile, max_bytes: int): ReadOutcome
func read_file_line(input: InputFile, max_bytes: int): ReadOutcome
func read_directory_entry(input: InputDirectory): ReadOutcome
func close_file_input(input: InputFile): bool
func close_directory_input(input: InputDirectory): bool
func close_file_input_on_exit(input: InputFile)
func close_directory_input_on_exit(input: InputDirectory)
func begin_atomic_output(path: string): Result<AtomicOutput,FsError>
func write_output_chunk(output: AtomicOutput, bytes: string): Result<bool,FsKind>
func commit_output(output: AtomicOutput): Result<bool,FsKind>
func discard_output(output: AtomicOutput): bool
func discard_output_on_exit(output: AtomicOutput)
```

## `std:json`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/json.aev)

Declared types: `JsonValidation`, `JsonSpan`, `JsonStringResult`, `JsonI64Result`, `JsonBoolResult`, `JsonCodepoint`.

```aev
func json_valid_at(offset: int): JsonValidation
func json_invalid_at(offset: int, code: int): JsonValidation
func json_space(text: string, start: int): int
func json_digit(b: int): bool
func json_hex(b: int): bool
func json_utf8_width(text: string, i: int, lead: int): int
func json_string(text: string, open: int): JsonValidation
func json_number(text: string, start: int): JsonValidation
func json_literal(text: string, start: int, expected: string): JsonValidation
func json_array(text: string, open: int, depth: int): JsonValidation
func json_object(text: string, open: int, depth: int): JsonValidation
func json_value(text: string, start: int, depth: int): JsonValidation
func json_validate(text: string): JsonValidation
func json_validate_object(text: string): JsonValidation
func json_span_error(code: int, offset: int): JsonSpan
func json_kind(byte: int): int
func json_span(text: string, start: int, depth: int): JsonSpan
func json_parse(text: string): JsonSpan
func json_check_span(text: string, span: JsonSpan, kind: int): int
func json_hex_value(byte: int): int
func json_hex_unit(text: string, start: int, end: int): int
func json_escape_scalar(text: string, slash: int, end: int): JsonCodepoint
func json_as_string(text: string, span: JsonSpan): JsonStringResult
func json_key_match(text: string, span: JsonSpan, key: string): int
func json_field(text: string, object: JsonSpan, key: string): JsonSpan
func json_index(text: string, array: JsonSpan, index: int): JsonSpan
func json_as_i64(text: string, span: JsonSpan): JsonI64Result
func json_as_bool(text: string, span: JsonSpan): JsonBoolResult
func json_i64(value: i64): string
func json_bool(value: bool): string
func json_quote(value: string): JsonStringResult
```

## `std:`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/lib.aev)

Convenience imports:

```aev
import "std:text";
import "std:io";
import "std:math";
import "std:collections";
```

## `std:log`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/log.aev)

Declared types: `Level`, `LogError`, `LogOutcome`, `LogPolicy`.

```aev
pub func log_policy(minimum: Level): LogPolicy
pub func log_disabled(): LogPolicy
pub func log_accepts(policy: LogPolicy, level: Level): bool
pub func log_limit_bytes(): int
pub func log_format_line(level: Level, source: string, message: string): Result<string, LogError>
pub func log_stderr(policy: LogPolicy, level: Level, source: string, message: string): LogOutcome
```

## `std:math`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/math.aev)

Declared types: `CheckedI32`, `CheckedI64`, `CheckedF64`.

```aev
pub func clamp(x: int, lo: int, hi: int): int
pub func pow_int(base: int, exp: int): int
pub func fact(n: int): int
func magnitude_int(value: int): u32
func gcd_unsigned(lhs: u32, rhs: u32): u32
pub func gcd_wide(a: int, b: int): i64
pub func lcm_wide(a: int, b: int): i64
pub func gcd(a: int, b: int): int
pub func lcm(a: int, b: int): int
pub func is_even(n: int): bool
pub func is_odd(n: int): bool
pub func pi(): float
pub func e(): float
func fit_int(n: i64): CheckedI32
pub func checked_gcd(a: int, b: int): CheckedI32
pub func checked_lcm(a: int, b: int): CheckedI32
pub func checked_pow_int(base: int, exp: int): CheckedI32
pub func checked_fact_int(n: int): CheckedI32
pub func checked_add_i64(lhs: i64, rhs: i64) : CheckedI64
pub func checked_mul_i64(lhs: i64, rhs: i64) : CheckedI64
pub func checked_pow_i64(base: i64, exp: int): CheckedI64
pub func checked_fact_i64(n: int): CheckedI64
pub func is_nan_f64(x: f64): bool
pub func is_finite_f64(x: f64): bool
pub func is_infinite_f64(x: f64): bool
func magnitude_f64(x: f64): f64
pub func hypot_f64(x: f64, y: f64): f64
pub func checked_lerp_f64(a: f64, b: f64, t: f64): CheckedF64
pub func fused_multiply_add(x: float, y: float, z: float): float
```

## `std:net`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/net.aev)

Declared types: `Family`, `NetError`, `Listener`, `Connection`, `ReceiveOutcome`, `WatchKind`, `Watch`, `Ready`.

```aev
pub func listen_loopback(family: Family, port: int, backlog: int): Result<Listener, NetError>
pub func listen_literal(family: Family, address: string, port: int, backlog: int): Result<Listener, NetError>
pub func local_port(listener: Listener): Result<int, NetError>
pub func connect_literal(family: Family, host: string, port: int, timeout_ms: int): Result<Connection, NetError>
pub func accept(listener: Listener, timeout_ms: int): Result<Connection, NetError>
pub func close_listener(listener: Listener): Result<bool, NetError>
pub func close_listener_on_exit(listener: Listener)
pub func close_connection(connection: Connection): Result<bool, NetError>
pub func close_connection_on_exit(connection: Connection)
pub func receive(connection: Connection, max_bytes: int, timeout_ms: int): ReceiveOutcome
pub func send_chunk(connection: Connection, bytes: string, timeout_ms: int): Result<int, NetError>
pub func watch_listener(listener: Listener): Watch
pub func watch_connection(connection: Connection, want_read: bool, want_write: bool): Watch
pub func max_watches(): int
pub func wait_ready(watches: Watch[], events: Ready[], timeout_ms: int): Result<int, NetError>
```

## `std:path`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/path.aev)

```aev
func path_join(base: string, right: string) : string
func path_is_absolute(path: string): bool
func path_basename(path: string): string
func path_parent(path: string): string
```

## `std:process`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/process.aev)

Declared types: `ProcessState`, `ProcessOutput`, `Child`, `ChildError`, `ChildIssue`, `ChildWait`.

```aev
pub func run(executable: string, arguments: string[], timeout_ms: int, max_bytes_per_stream: int): ProcessOutput
pub func spawn(executable: string, arguments: string[]): Result<Child, ChildIssue>
pub func wait_with_timeout(child: Child, timeout_ms: int): ChildWait
pub func release(child: Child): Result<bool, ChildIssue>
```

## `std:random`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/random.aev)

Declared types: `Generator`, `RandomIssue`.

```aev
pub func seeded(seed: i64): Generator
pub func next_integer(source: ref Generator): Result<int, RandomIssue>
pub func between(source: ref Generator, low: int, high_exclusive: int): Result<int, RandomIssue>
```

## `std:regex`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/regex.aev)

Declared types: `RegexCode`, `RegexIssue`, `RxFrag`, `RxFrame`, `RxProgram`.

```aev
func rx_absent(): RxFrag
func rx_frame(): RxFrame
func rx_bad(code: RegexCode, at: int): Result<RxProgram, RegexIssue>
func rx_state(s: int[], n: ref int, op: int, a: int, b: int, byte: int): int
func rx_atom(s: int[], n: ref int, op: int, byte: int): RxFrag
func rx_cat(s: int[], a: RxFrag, b: RxFrag): RxFrag
func rx_alt(s: int[], n: ref int, a: RxFrag, b: RxFrag): RxFrag
func rx_quant(s: int[], n: ref int, a: RxFrag, q: int): RxFrag
func rx_hex(c: int): int
func rx_compile(p: string, s: int[]): Result<RxProgram, RegexIssue>
func rx_add(marks: int[], q: int[], slot: int, stamp: int, target: int, tail: ref int)
func rx_closure(s: int[], marks: int[], q: int[], slot: int, pos: int, length: int, root: int)
func rx_test_work(p: string, subject: string, search: bool): Result<bool, RegexIssue>
func rx_test(p: string, subject: string, search: bool): Result<bool, RegexIssue>
pub func regex_full_match(pattern: string, subject: string): Result<bool, RegexIssue>
pub func regex_contains(pattern: string, subject: string): Result<bool, RegexIssue>
```

## `std:stream`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/stream.aev)

Declared types: `SourceKind`, `ReadError`, `ReadOutcome`, `Reader`, `SinkKind`, `WriteError`, `Writer`, `CopyError`, `CopyIssue`.

```aev
pub func from_memory(bytes: string): Reader
pub func borrow_file(token: int): Reader
pub func borrow_tcp_input(token: int, timeout_ms: int): Reader
pub func max_chunk(): int
pub func read(reader: ref Reader, limit: int): ReadOutcome
pub func to_stdout(): Writer
pub func borrow_atomic_file(token: int): Writer
pub func borrow_tcp_output(token: int, timeout_ms: int): Writer
pub func write_chunk(target: Writer, bytes: string): Result<bool, WriteError>
pub func copy(source: ref Reader, target: Writer, chunk_bytes: int, maximum: i64): Result<i64, CopyIssue>
```

## `std:tar`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/tar.aev)

Declared types: `EntryKind`, `TarCode`, `TarIssue`, `Entry`, `Member`.

```aev
pub func archive_limit(): int
pub func read_entry(input: string, offset: int, entry_limit: int): Result<Entry, TarIssue>
pub func write_archive(items: Member[], output_limit: int): Result<string, TarIssue>
```

## `std:task`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/task.aev)

Declared types: `WaitStatus`, `CancelStatus`.

```aev
pub func open(workers: int, capacity: int): int
pub func cancel(pool: int, job: int): int
pub func take_i64(pool: int, job: int, result: ref i64): int
pub func close(pool: int): bool
pub func close_on_exit(pool: int)
pub func wait_i64_for(pool: int, job: int, timeout_ms: int, result: ref i64): WaitStatus
pub func request_cancel(pool: int, job: int): CancelStatus
```

## `std:terminal`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/terminal.aev)

Declared types: `Viewport`, `KeyInput`, `KeyOpenError`, `KeyReadError`, `ArrowKey`, `KeyEvent`.

```aev
func is_output_tty(): bool
func size(): Viewport
func move_to(row: int, column: int): bool
func clear_screen(): bool
func hide_cursor(): bool
func show_cursor(): bool
func reset_style(): bool
func foreground_rgb(r: int, g: int, b: int): bool
func background_rgb(r: int, g: int, b: int): bool
func open_keys(): int
func read_key(handle: int, timeout_ms: int): int
func close_keys(handle: int): bool
func open_input(): Result<KeyInput,KeyOpenError>
func read_event(input: KeyInput, timeout_ms: int): KeyEvent
func close_input(input: KeyInput): bool
func close_input_on_exit(input: KeyInput)
```

## `std:testing`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/testing.aev)

Declared types: `TestTally`.

```aev
pub func test_tally(): TestTally
pub func test_check(tally: ref TestTally, label: string, condition: bool): bool
pub func test_check_bytes(tally: ref TestTally, label: string, actual: string, expected: string): bool
pub func test_check_ok<T,E>(tally: ref TestTally, label: string, actual: Result<T,E>): bool
pub func test_check_err<T,E>(tally: ref TestTally, label: string, actual: Result<T,E>): bool
pub func test_status(tally: TestTally): int
pub func test_finish(tally: ref TestTally): int
```

## `std:text`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/text.aev)

Declared types: `TextCode`.

```aev
pub func is_empty(s: string) : bool
pub func repeat(s: string, n: int) : string
pub func pad_left(s: string, width: int, fill: string) : string
pub func pad_right(s: string, width: int, fill: string) : string
pub func index_of(s: string, needle: string) : int
pub func last_index_of(s: string, needle: string) : int
pub func count(s: string, needle: string) : int
pub func strip_prefix(s: string, prefix: string) : string
pub func strip_suffix(s: string, suffix: string) : string
pub func equals_ignore_case(a: string, b: string) : bool
pub func text_max_bytes(): int
pub func text_max_parts(): int
pub func split_literal(input: string, delimiter: string, max_splits: int): Result<string[], TextCode>
pub func replace_literal(input: string, needle: string, replacement: string, maximum: int): Result<string, TextCode>
pub func join_bounded(parts: string[], separator: string): Result<string, TextCode>
```

## `std:time`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/time.aev)

```aev
func monotonic_ns(): i64
func elapsed_ns(start: i64, finish: i64): i64
func sleep_ns(duration: i64): int
func sleep_ms(duration: int): int
```

## `std:tls`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/tls.aev)

Declared types: `Server`, `Session`, `TlsIssue`, `ReceiveOutcome`.

```aev
pub func server_open(certificate_chain: string, private_key: string): Result<Server, TlsIssue>
pub func server_close(server: Server): Result<bool, TlsIssue>
pub func server_close_on_exit(server: Server)
pub func accept_over(server: Server, tcp_token: int, timeout_ms: int): Result<Session, TlsIssue>
pub func receive(session: Session, limit: int, timeout_ms: int): ReceiveOutcome
pub func send_chunk(session: Session, data: string, timeout_ms: int): Result<int, TlsIssue>
pub func close(session: Session, timeout_ms: int): Result<bool, TlsIssue>
pub func discard_on_exit(session: Session)
```

## `std:tzif`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/tzif.aev)

Declared types: `Error`, `Zone`, `Offset`, `Header`, `FixedTail`.

```aev
pub func max_bytes(): int
pub func max_transitions(): int
pub func parse(data: string): Zone
pub func lookup(zone: Zone, epoch_seconds: i64): Result<Offset, Error>
```

## `std:udp`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/udp.aev)

Declared types: `Family`, `Socket`, `UdpError`, `Endpoint`, `Datagram`.

```aev
pub func max_datagram(): int
pub func bind(endpoint: Endpoint): Result<Socket, UdpError>
pub func close(socket: Socket): Result<bool, UdpError>
pub func close_on_exit(socket: Socket)
pub func local(socket: Socket): Result<Endpoint, UdpError>
pub func send_to(socket: Socket, peer: Endpoint, data: string, timeout_ms: int): Result<int, UdpError>
pub func receive_from(socket: Socket, capacity: int, timeout_ms: int): Result<Datagram, UdpError>
```

## `std:unicode`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/unicode.aev)

Declared types: `NormalizationForm`, `UnicodeError`, `UnicodeIssue`.

```aev
pub func max_input_bytes(): int
pub func max_output_bytes(): int
pub func normalize(input: string, form: NormalizationForm): Result<string, UnicodeIssue>
pub func casefold(input: string): Result<string, UnicodeIssue>
pub func unicode_data_version(): string
```

## `std:url`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/url.aev)

Declared types: `UrlCode`, `UrlIssue`, `HttpUrl`.

```aev
pub func max_component_bytes(): int
pub func encode_component(input: string): Result<string, UrlIssue>
pub func decode_component(input: string): Result<string, UrlIssue>
pub func encode_query_value(input: string): Result<string, UrlIssue>
pub func decode_query_value(input: string): Result<string, UrlIssue>
pub func parse_http(input: string): Result<HttpUrl, UrlIssue>
```

## `std:utf8`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/utf8.aev)

Declared types: `Utf8Scalar`, `Utf8Validation`, `Utf8Encoding`, `Utf8Code`, `Utf8Issue`.

```aev
pub func utf8_decode_at(text: string, offset: int): Utf8Scalar
pub func utf8_validate(text: string): Utf8Validation
pub func utf8_encode(scalar: int): Utf8Encoding
pub func utf8_max_transform_bytes(): int
pub func utf8_slice(text: string, first: int, end: int): Result<string, Utf8Issue>
pub func utf8_reverse_scalars(text: string): Result<string, Utf8Issue>
```

## `std:xml`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/xml.aev)

Declared types: `XmlCode`, `EventKind`, `XmlIssue`, `Event`, `Reader`, `DeclField`.

```aev
pub func max_bytes(): int
pub func max_depth(): int
pub func max_attributes(): int
pub func max_name_bytes(): int
pub func reader(source: string): Reader
pub func read_event(r: ref Reader): Result<Event, XmlIssue>
pub func escape_text(input: string): Result<string, XmlIssue>
pub func escape_attribute(input: string): Result<string, XmlIssue>
pub func text_element(name: string, content: string): Result<string, XmlIssue>
pub func write_attribute(name: string, content: string): Result<string, XmlIssue>
pub func start_element(name: string): Result<string, XmlIssue>
pub func end_element(name: string): Result<string, XmlIssue>
pub func empty_element(name: string): Result<string, XmlIssue>
```

## `std:zip`

[Module source](https://github.com/AevixLang/AevixLanguage/blob/v0.19.1/stdlib/zip.aev)

Declared types: `ZipCode`, `ZipIssue`, `Directory`, `Entry`, `Member`.

```aev
pub func archive_limit(): int
pub func entry_limit(): int
pub func open_directory(data: string): Result<Directory, ZipIssue>
pub func read_entry(data: string, directory: Directory, offset: int, max_payload: int): Result<Entry, ZipIssue>
pub func read_payload(input: string, entry: Entry, maximum: int): Result<string, ZipIssue>
pub func write_payload_limit(): int
pub func write_archive(items: Member[], output_limit: int): Result<string, ZipIssue>
```

Indexed 525 function declarations in 48 module files.
