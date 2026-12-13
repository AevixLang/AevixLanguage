# Static key contracts for generic declarations

**English** · [Русский](ru/generic-key-contracts.md)

`K: MapKey` on a generic function or record requires the concrete type used
as `K` to have one hash function and one equality function. For a bounded
parameter in a generic function, `K.map_hash(key)` and
`K.map_equal(left, right)` are static calls to those functions. The compiler
specializes the enclosing generic by nominal type and does not store a
policy object, box values, or make an indirect call.

In a module that owns the key:

```aev
pub struct OrderId implements MapKey(hash_order, equal_order) {
    value: int
}

func hash_order(key: OrderId): i64 { return to_i64(key.value); }
func equal_order(left: OrderId, right: OrderId): bool {
    return left.value == right.value;
}
```

In a library that uses keys:

```aev
pub func key_hash<K: MapKey>(key: K): i64 { return K.map_hash(key); }
pub func key_equal<K: MapKey>(left: K, right: K): bool {
    return K.map_equal(left, right);
}
pub struct Entry<K: MapKey,V> { key: K, value: V }
```

Import the two modules and call `keys.key_hash(id)`, where `id` is an
`orders.OrderId`; an explicit `keys.key_hash<orders.OrderId>(id)` works too.
The private witness functions do not become public imports. The key must
be `int` (including its `i32` spelling) or a non-generic record with one or
more numeric or Boolean scalar fields. Records that contain slices,
strings, arrays, nested values, or other aliased storage are not admitted
by this initial contract. The witness functions must be declared in the
record's source module, be non-generic, and have the exact signatures
`(K): i64` and `(K,K): bool` by value. Ordinary checks still apply to the
body of each witness and to each invocation.

Equality must be deterministic and an equivalence relation, and equal
keys must always return the same hash. Unequal keys may collide. Do not
depend on mutable global state or mutate external state in a witness.
The compiler checks shape and signatures, not the algebraic laws. Hashes
are signed `i64` values: code mapping a hash to a bucket must handle
negative remainders without using `abs(INT64_MIN)`.

The contract does not add a general interface system, first-class functions
or structural equality. Raw `--parse-only` output remains an incomplete
syntax inspection format; the normal frontend validates and resolves
contracts before emitting its unchanged backend AST schema.
