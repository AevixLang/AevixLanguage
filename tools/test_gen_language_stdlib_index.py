"""Check the inventory recognizes real multiline Aevix function signatures."""
from pathlib import Path
import runpy

import pytest

MODULE = runpy.run_path(str(Path(__file__).with_name("gen-language-stdlib-index.py")))


def test_multiline_function_signature_is_indexed_once():
    source = (
        'import "std:net" as net;\n'
        'pub func write_response(session: Session, status: int,\n'
        '                        body: string): Result<bool, ExchangeIssue> {\n'
        '    return Result<bool, ExchangeIssue>.Ok(true);\n'
        '}\n'
    )
    lines = list(MODULE["logical_declarations"](source, "stdlib/http.aev"))
    signatures = [m[0].strip() for line in lines if (m := MODULE["FUNCTION"].match(line))]
    assert signatures == [
        "pub func write_response(session: Session, status: int, body: string): Result<bool, ExchangeIssue>"
    ]


def test_incomplete_signature_is_an_error():
    with pytest.raises(ValueError, match="ended before its body"):
        list(MODULE["logical_declarations"]("pub func broken(\n", "stdlib/broken.aev"))


def test_constrained_type_parameters_stay_in_signature():
    lines = list(MODULE["logical_declarations"](
        "pub func map_put<K: MapKey,V>(m: ref Map<K,V>,\n"
        "  key: K, value: V): Result<MapWrite, MapError> {\n",
        "stdlib/hash_map.aev",
    ))
    assert MODULE["FUNCTION"].match(lines[0])[0].strip() == (
        "pub func map_put<K: MapKey,V>(m: ref Map<K,V>, key: K, value: V): Result<MapWrite, MapError>"
    )
    declaration = MODULE["TYPE"].match("pub struct Map<K: MapKey,V> { slots: K[] }")
    assert declaration.groups() == ("Map", "<K: MapKey,V>")


def test_public_inventory_applies_module_export_mode():
    declarations = MODULE["filtered_declarations"]
    source = "struct Internal { value: int }\nfunc helper(): int { return 1; }\npub func expose(): int { return helper(); }\n"
    assert list(declarations(source, "module.aev", True)) == [
        "pub func expose(): int { return helper(); }"
    ]
    assert len(list(declarations(source, "module.aev", False))) == 3
    assert len(list(declarations("func legacy(): int { return 1; }\n", "old.aev", True))) == 1
