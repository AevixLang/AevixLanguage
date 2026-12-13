# A generic hash map

**English** · [Русский](ru/stdlib-hash-map.md) · [Key contract](generic-key-contracts.md)

`std:hash_map` provides `Map<K: MapKey,V>`. It stores specialized keys and
values directly and does not change `std:collections` or `StringMap<T>`.
Use `int` or [a nominal record with a key contract](generic-key-contracts.md)
as the key; use a value that the language can store in a slice and return
via `Option<V>`.

```aev
import "std:hash_map" as maps;

let counts = maps.new_map<int,int>();
match (maps.map_put<int,int>(ref counts, -7, 42)) {
    case Result.Ok(outcome): { print outcome; }
    case Result.Err(problem): { print problem; }
}
match (maps.map_get<int,int>(counts, -7)) {
    case Result.Ok(found): {
        match (found) {
            case Option.Some(count): { print count; }
            case Option.None: { print "missing"; }
        }
    }
    case Result.Err(problem): { print problem; }
}
```

| Operation | Return |
| --- | --- |
| `new_map<K,V>()` | `Map<K,V>` with capacity for 16 slots initially |
| `map_get<K,V>(map, key)` | `Result<Option<V>, MapError>` |
| `map_put<K,V>(ref map, key, value)` | `Result<MapWrite, MapError>`; `Inserted` or `Replaced` |
| `map_remove<K,V>(ref map, key)` | `Result<Option<V>, MapError>` with the old value if present |
| `map_len<K,V>(map)` | `Result<int, MapError>` |
| `map_clear<K,V>(ref map)` | `Result<int, MapError>` with the number of removed entries |

Always use the constructor, leave its fields alone, and pass a single
mutable owner by `ref`. Copying the descriptor does not copy its storage
or create an independent table. The owner is the epoch that allocated the
table. Calls from a different epoch return `WrongEpoch`, including reads.
Use the normal lifetime rules for values containing arena-backed data.
The map is not synchronized or an inter-task transport.

`Ok(None)` means the key is not present; `Ok(Some(0))` is a present value.
`InvalidStorage` reports invalid lengths or size in a descriptor, not a
guarantee that manually assembled descriptors or edited fields are
supported. At most 786,432 entries can occupy 1,048,576 slots. At that
limit an absent key returns `AtCapacity` instead of expanding; replacing
a present entry still works. Allocation uses the normal arena allocator;
this API does not catch process allocation failure.

A full probe is bounded by the current capacity. The table grows at
75% occupancy; it carries cached hashes across growth and deletion,
handles wrapped probe chains, and accepts any signed `i64` hash.
Clearing keeps the current allocation and growth retains old backing
allocation until epoch reclamation. There is no iteration-order promise,
resistance promise for hostile collisions, or guarantee that arbitrary
witnesses obey their equality and hash contract.
