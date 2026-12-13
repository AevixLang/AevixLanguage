"""Check Map with nominal keys against independent results and native bounds."""
from pathlib import Path

from test_tagged_enum import run_native_examples


OWNER = '''
pub struct OrderId implements MapKey(hash_order, equal_order) { value: int }
func hash_order(key: OrderId): i64 {
    if (key.value == 0) { return to_i64(-9223372036854775808); }
    return to_i64(-1);
}
func equal_order(left: OrderId, right: OrderId): bool { return left.value == right.value; }
'''


SHARED = '''
import "std:hash_map" as maps;

func test_read(result: Result<Option<int>, maps.MapError>): int {
    match (result) {
        case Result.Ok(item): {
            return match (item) { case Option.Some(value) => value, case Option.None => -1 };
        }
        case Result.Err(error): { return -2; }
    }
    return -3;
}
func length(result: Result<int, maps.MapError>): int {
    return match (result) { case Result.Ok(value) => value, case Result.Err(error) => -1 };
}
func wrote(result: Result<maps.MapWrite, maps.MapError>): int {
    match (result) {
        case Result.Ok(write): {
            return match (write) {
                case maps.MapWrite.Inserted => 1,
                case maps.MapWrite.Replaced => 2
            };
        }
        case Result.Err(problem): {
            return match (problem) {
                case maps.MapError.WrongEpoch => -1,
                case maps.MapError.InvalidStorage => -2,
                case maps.MapError.AtCapacity => -3
            };
        }
    }
    return -4;
}
'''


def test_native_generic_map_nominal_keys_collide_grow_and_delete_across_wrap():
    run_native_examples({"nominal-map": (SHARED + '''
import "owner.aev" as ids;
let orders = maps.new_map<ids.OrderId,int>();
let id = ids.OrderId { 0 };
assert(wrote(maps.map_put<ids.OrderId,int>(ref orders, id, 0)) == 1);
assert(wrote(maps.map_put<ids.OrderId,int>(ref orders, ids.OrderId { 1 }, 11)) == 1);
assert(wrote(maps.map_put<ids.OrderId,int>(ref orders, ids.OrderId { 2 }, 22)) == 1);
id.value = 99;
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 0 })) == 0);
assert(test_read(maps.map_remove<ids.OrderId,int>(ref orders, ids.OrderId { 1 })) == 11);
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 2 })) == 22);
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 1 })) == -1);
let row = 3;
while (row < 101) {
    assert(wrote(maps.map_put<ids.OrderId,int>(ref orders, ids.OrderId { row }, row * 10)) == 1);
    row += 1;
}
assert(wrote(maps.map_put<ids.OrderId,int>(ref orders, ids.OrderId { 3 }, 77)) == 2);
assert(length(maps.map_len<ids.OrderId,int>(orders)) == 100);
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 0 })) == 0);
assert(test_read(maps.map_remove<ids.OrderId,int>(ref orders, ids.OrderId { 3 })) == 77);
assert(test_read(maps.map_remove<ids.OrderId,int>(ref orders, ids.OrderId { 100 })) == 1000);
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 99 })) == 990);
epoch {
    assert(wrote(maps.map_put<ids.OrderId,int>(ref orders, ids.OrderId { 4 }, 5)) == -1);
    assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 4 })) == -2);
}
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 4 })) == 40);
assert(length(maps.map_clear<ids.OrderId,int>(ref orders)) == 98);
assert(length(maps.map_len<ids.OrderId,int>(orders)) == 0);
assert(test_read(maps.map_get<ids.OrderId,int>(orders, ids.OrderId { 4 })) == -1);
print "nominal-map-ok";
''', "nominal-map-ok\n")}, files={"owner.aev": OWNER})


def test_native_generic_map_matches_independent_dictionary_through_churn():
    expected = []
    values = {}
    seed = 41
    for step in range(900):
        seed = (seed * 109 + 89) % 991
        key = (seed % 94) - 53
        if seed % 3 == 0:
            action = values.pop(key, -1)
        else:
            action = 1 if key not in values else 2
            values[key] = step
        probe = ((seed * 71) % 94) - 53
        expected.append(f"{action} {values.get(probe, -1)} {len(values)}\n")
    run_native_examples({"dictionary-oracle": (SHARED + '''
let numbers = maps.new_map<int,int>();
let seed = 41;
let step = 0;
while (step < 900) {
    seed = (seed * 109 + 89) % 991;
    let key = (seed % 94) - 53;
    let action = 0;
    if (seed % 3 == 0) {
        action = test_read(maps.map_remove<int,int>(ref numbers, key));
    } else {
        action = wrote(maps.map_put<int,int>(ref numbers, key, step));
    }
    let probe = ((seed * 71) % 94) - 53;
    print action, test_read(maps.map_get<int,int>(numbers, probe)), length(maps.map_len<int,int>(numbers));
    step += 1;
}
''', "".join(expected))})


def test_native_generic_map_distinguishes_storage_error_and_missing_value():
    run_native_examples({"bad-storage": (SHARED + '''
let values = maps.new_map<int,int>();
print test_read(maps.map_get<int,int>(values, 1));
values.states = new int[1];
print wrote(maps.map_put<int,int>(ref values, 1, 0));
print test_read(maps.map_get<int,int>(values, 1));
''', "-1\n-2\n-2\n")})


def test_native_generic_map_preserves_nominal_record_values_after_delete():
    source = Path(__file__).with_name("stdlib_hash_map") / "record_value.aev"
    run_native_examples(
        {"record-value": (source.read_text(encoding="utf-8"), "map-record-value-ok\n")},
        files={"owner.aev": OWNER},
    )
