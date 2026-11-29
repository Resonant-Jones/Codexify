import hashlib
import json
import re
import shutil

from scripts.design_system import generate_codexify_tokens as generator


def test_kotlin_represents_every_resolved_token():
    source, resolved = generator.load_tokens()
    kotlin = (generator.ROOT / generator.KOTLIN).read_text()
    digest = hashlib.sha256(
        json.dumps(source, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert "DO NOT EDIT" in kotlin
    assert f"Canonical source SHA-256: {digest}" in kotlin
    scalar_fields = {
        "dimension": "logicalUnits",
        "textRelativeDimension": "textScale",
        "duration": "milliseconds",
        "ratio": "weight",
    }
    groups = dict(re.findall(r"    object (\w+) \{\n(.*?)\n    \}", kotlin, re.S))
    assert groups.keys() == {group.title() for group in generator.GROUPS}
    for group in generator.GROUPS:
        declarations = re.findall(r"val `(\w+)`: (\w+) = (.+)", groups[group.title()])
        assert [name for name, _, _ in declarations] == sorted(source[group])
        for name, type_name, expression in declarations:
            token = resolved[f"{group}.{name}"]
            kind, value = token["type"], token["value"]
            assert type_name == (
                "SRGBColor" if kind == "color" else kind[0].upper() + kind[1:]
            )
            if isinstance(value, str):
                assert expression == f"{type_name}.`{value}`"
            else:
                constructor = re.fullmatch(r"(\w+)\((.+)\)", expression)
                assert constructor and constructor[1] == type_name
                fields = dict(arg.split(" = ") for arg in constructor[2].split(", "))
                expected = (
                    value if isinstance(value, dict) else {scalar_fields[kind]: value}
                )
                assert {key: float(v) for key, v in fields.items()} == expected


def test_kotlin_enums_match_schema():
    schema = json.loads((generator.ROOT / generator.SCHEMA).read_text())
    kotlin = generator.render()[generator.KOTLIN].decode()
    enums = dict(re.findall(r"enum class (\w+) \{ (.+?) \}", kotlin))
    for variant in schema["$defs"]["token"]["oneOf"]:
        props = variant["properties"]
        cases = props.get("value", {}).get("enum")
        if cases:
            kind = props["type"]["const"]
            entries = enums.pop(kind[0].upper() + kind[1:])
            assert re.findall(r"`(\w+)`", entries) == cases
    assert not enums


def test_generation_is_repeatable_and_check_detects_kotlin_drift(tmp_path):
    for path in [generator.SOURCE, generator.SCHEMA]:
        (tmp_path / path).parent.mkdir(exist_ok=True)
        shutil.copyfile(generator.ROOT / path, tmp_path / path)
    assert generator.generate(tmp_path)
    kotlin = tmp_path / generator.KOTLIN
    expected = kotlin.read_bytes()
    assert generator.generate(tmp_path)
    assert kotlin.read_bytes() == expected
    assert generator.generate(tmp_path, check=True)
    kotlin.write_bytes(expected + b"// stale\n")
    assert not generator.generate(tmp_path, check=True)
    assert kotlin.read_bytes() == expected + b"// stale\n"
    kotlin.unlink()
    assert not generator.generate(tmp_path, check=True)
    assert not kotlin.exists()
