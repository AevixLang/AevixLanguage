# User-defined generics and collections

**English** · [Русский](generics.ru.md)

A type parameter stands for one concrete type. Declare parameters on a
function or a record, and give explicit types in the same order when they are needed at
the use site. Public modules can export these declarations with `pub`.

```aev
struct Box<T> { item: T }
func wrapped<T>(item: T): Box<T> { return Box<T> { item }; }

let points = wrapped<i64>(42);
let label = wrapped<string>("forty-two");
```

A `Box<i64>` and `Box<string>` are distinct nominal types, even when two
specializations share the same size. A value does not carry a runtime type
tag for its generic arguments. After substitution the compiler checks the
concrete signatures, ownership, references, arena escapes and cleanup
normally; it does not bypass those checks or introduce boxing. For concrete
storage rules, see [Storage and lifetime](storage.md).

Explicit type arguments can be forwarded from another generic declaration.
A generic function may call the same concrete specialization recursively.
The frontend materializes each concrete combination once within the build
and limits specialization growth. Incorrect arity, mismatched concrete types,
or invalid use of a substituted type are errors. Function calls may omit type arguments when the argument types yield a
single exact solution. For instance `first(names)` infers the type from
a `string[]` argument to a `T[]` parameter. A repeated parameter type must
agree at every known use; the compiler does not widen or infer from the
expected return type. Keep explicit `<...>` when the evidence is missing
or conflicts. There is still no trait system or arbitrary nesting.

When a generic call has the wrong type or arity, the diagnostic identifies
the use in the calling file and names the location of the generic declaration.
When a substituted body violates a lifetime rule, the primary diagnostic stays
on that body and names the first instantiation that required it. Imported
modules keep their original source paths.

## Collections

| Type | Supported inputs | What it offers |
| --- | --- | --- |
| `List<T>` | Supported concrete value types | Growable indexed sequence; `list_get` and `list_pop` return `Option<T>`. |
| `StringMap<T>` | String keys and supported concrete values | Hash lookup, replacement, and removal. Missing and zero are different. |
| `OrderedSet<T>` | Comparable numeric values, including integers and floats | Sorted indexing and binary-search membership; duplicate insert returns false. |

Open these with `import "std:collections" as collections;`. Collections
own arena storage and reject operations from another epoch. Pass a collection
with `ref` to mutate it; assigning its descriptor does not deep-copy the
backing array. The list grows to 1,048,576 elements; the dictionary grows to a
table with 1,048,576 slots at a 75 percent load boundary; the ordered set supports
at most 65,536 elements and rejects NaN as a key. An ordered set insertion or
deletion can shift later elements. The legacy monomorphic collections remain.

See [the runnable example](examples/generic_collections.aev) for a program
using multiple concrete types.

## Nominal keys and `Map<K,V>`

A by-value flat record implements the `MapKey` contract by naming two
functions. For example, `struct OrderId implements MapKey(hash_order,
equal_order) { value: int }` needs a hash `(OrderId): i64` and an equality
function `(OrderId, OrderId): bool`. Equal keys must always hash equally.
The functions receive copies; no borrowed slice or string field can occur
in a key. Built-in `int`/ `i32` keys already satisfy the contract. Generic
functions use `K: MapKey`, `K.map_hash(key)` and `K.map_equal(a, b)`; the selected
functions are bound for the concrete specialization, not looked up in a
runtime trait object. This is one specific contract, not general traits.

Import `std:hash_map` separately. A `Map<K,V>` stores typed keys and values;
`map_put` distinguishes inserting from replacing, and `map_get` and
`map_remove` distinguish a missing key from a stored zero. These operations
return a typed error for wrong-epoch use or invalid storage, and a write may
also hit the capacity limit. The table starts at 16 slots and can grow to
1,048,576 at a 75 percent load boundary. Copying the descriptor does not
make another table. Calls such as `map_get(orders, key)` infer `K` and `V`
from a known `Map<K,V>` argument. This works only for matching nominal
records with exactly matching fixed arguments; another record with the same
fields, missing argument types, or conflicting evidence cannot be substituted.
Use explicit `<K,V>` when there is not enough argument information.
