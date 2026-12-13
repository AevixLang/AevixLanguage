"""Static MapKey witnesses cross imports without changing the backend AST."""
import json

import pytest

from test_tagged_enum import BUILD, command, parse_example, run_native_examples, success


LIBRARY = """
import "unrelated.aev" as K;
pub struct Entry<K: MapKey,V> { key: K, value: V }
pub func key_hash<K: MapKey>(key: K): i64 { return K.map_hash(key); }
pub func same<K: MapKey>(left: K, right: K): bool {
    return K.map_equal(left, right);
}
pub func forwarded<K: MapKey>(key: K): i64 { return key_hash(key); }
func identity<T>(value: T): T { return value; }
pub func inferred_from_hash<K: MapKey>(key: K): i64 { return identity(K.map_hash(key)); }
pub func checked_only_by_instantiation<T>(key: T): i64 {
    return key_hash<T>(key);
}
"""

OWNER = """
pub struct OrderId implements MapKey(hash_order, equal_order) { value: int }
func hash_order(key: OrderId): i64 { return to_i64(key.value) - 100; }
func equal_order(left: OrderId, right: OrderId): bool { return left.value == right.value; }
pub struct Unregistered { value: int }
"""


def fixture(tmp_path, owner=OWNER):
    (tmp_path / "key.aev").write_text(owner)
    (tmp_path / "lib.aev").write_text(LIBRARY)
    (tmp_path / "unrelated.aev").write_text(
        "pub func map_hash(key: int): i64 { return to_i64(700); }\n"
        "pub func map_equal(left: int, right: int): bool { return false; }\n")
    return 'import "key.aev" as ids;\nimport "lib.aev" as lib;\n'


def collect_calls(value):
    if isinstance(value, dict):
        if value.get("type") == "Call":
            yield value["callee"]
        for child in value.values():
            yield from collect_calls(child)
    elif isinstance(value, list):
        for child in value:
            yield from collect_calls(child)


def test_map_key_lowers_to_private_direct_calls_across_modules(tmp_path):
    imports = fixture(tmp_path)
    source, tree = parse_example(tmp_path, imports + """
let id = ids.OrderId { 7 };
let entry = lib.Entry<ids.OrderId,int> { id, 42 };
print lib.key_hash(id), lib.forwarded(ids.OrderId { 9 }), entry.value;
print lib.same(id, ids.OrderId { 7 }), lib.same(id, ids.OrderId { 8 });
print lib.inferred_from_hash(12), lib.inferred_from_hash(id), lib.same(7, 7);
""")
    ast = json.loads(tree.read_text())
    assert ast["schemaVersion"] == 9
    calls = list(collect_calls(ast))
    assert "$MapKey$int$hash" in calls and "$MapKey$int$equal" in calls, calls
    assert any(name.startswith("$Private$") and name.endswith("$hash_order") for name in calls)
    assert any(name.startswith("$Private$") and name.endswith("$equal_order") for name in calls)
    assert "K.map_hash" not in calls
    assert not any(name.endswith("__map_hash") or name.endswith("__map_equal") for name in calls)
    success(BUILD / "aevix-sema", tree, source, cwd=tmp_path)


@pytest.mark.parametrize(("expression", "expected"), [
    ("lib.key_hash(ids.Unregistered { 3 })", b"does not implement MapKey"),
    ("lib.checked_only_by_instantiation(ids.Unregistered { 3 })", b"does not implement MapKey"),
    ("lib.Entry<ids.Unregistered,int> { ids.Unregistered { 3 }, 0 }", b"does not implement MapKey"),
    ("lib.key_hash(\"text\")", b"does not implement MapKey"),
])
def test_map_key_missing_contract_is_reported_at_concrete_use(tmp_path, expression, expected):
    imports = fixture(tmp_path)
    source = tmp_path / "main.aev"
    tree = tmp_path / "main.json"
    source.write_text(imports + "func example() {\n  print\n    " + expression + ";\n}\n")
    result = command(BUILD / "aevix-frontend", source, "-o", tree, cwd=tmp_path)
    assert result.returncode != 0 and not tree.exists(), result.stderr
    assert expected in result.stderr, result.stderr
    assert b"main.aev:5:" in result.stderr, result.stderr
    assert b"lib.aev" in result.stderr, result.stderr


@pytest.mark.parametrize(("owner", "expected"), [
    (OWNER.replace("key: OrderId): i64", "key: ref OrderId): i64"), b"MapKey hash"),
    (OWNER.replace("right: OrderId): bool", "right: OrderId): int"), b"MapKey equality"),
    (OWNER.replace("{ value: int }", "{ value: int[] }", 1), b"flat scalar record"),
    (OWNER.replace("MapKey(hash_order, equal_order)", "MapKey(missing, equal_order)"),
     b"declared in the record's module"),
])
def test_map_key_rejects_bad_witnesses_and_borrowable_keys(tmp_path, owner, expected):
    imports = fixture(tmp_path, owner)
    source = tmp_path / "main.aev"
    tree = tmp_path / "main.json"
    source.write_text(imports + "print lib.key_hash(ids.OrderId { 3 });\n")
    result = command(BUILD / "aevix-frontend", source, "-o", tree, cwd=tmp_path)
    assert result.returncode != 0 and not tree.exists(), result.stderr
    assert expected in result.stderr, result.stderr


def test_map_key_policy_stays_frontend_only_in_parse_only(tmp_path):
    fixture(tmp_path)
    source = tmp_path / "key.aev"
    tree = tmp_path / "key.json"
    success(BUILD / "aevix-frontend", source, "--parse-only", "-o", tree, cwd=tmp_path)
    ast = json.loads(tree.read_text())
    assert ast["schemaVersion"] == 9 and "map_key_policy" not in tree.read_text()
    assert ast["body"][0]["name"] == "OrderId"


def test_map_key_executes_without_runtime_dispatch():
    run_native_examples({"map-key-static-dispatch": (OWNER + """
func key_hash<K: MapKey>(key: K): i64 { return K.map_hash(key); }
func same<K: MapKey>(left: K, right: K): bool {
    return K.map_equal(left, right);
}
let id = OrderId { 7 };
let count = 0;
if (same(id, OrderId { 7 }) && !same(id, OrderId { 8 }) && same(7, 7)) {
    count = 1;
}
print key_hash(id), key_hash(41), count;
""", "-93 41 1\n")})


def test_map_key_witness_is_not_a_public_export(tmp_path):
    imports = fixture(tmp_path)
    source, tree = parse_example(tmp_path, imports + "print ids.hash_order(ids.OrderId { 3 });\n")
    result = command(BUILD / "aevix-sema", tree, source, cwd=tmp_path)
    assert result.returncode != 0
    assert b"call to undefined function" in result.stderr, result.stderr


def test_map_key_uses_witness_even_when_flat_name_matches_builtin(tmp_path):
    source, tree = parse_example(tmp_path, """
struct Key implements MapKey(len, equals) { value: int }
func len(key: Key): i64 { return to_i64(key.value); }
func equals(left: Key, right: Key): bool { return left.value == right.value; }
func hash<K: MapKey>(key: K): i64 { return K.map_hash(key); }
print hash(Key { 7 });
""")
    ast = json.loads(tree.read_text())
    assert "$MapKey$witness$len" in collect_calls(ast)
    success(BUILD / "aevix-sema", tree, source, cwd=tmp_path)
