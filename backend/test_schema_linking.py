"""Unit tests for schema linking parser + column filter logic. No Ollama needed."""
from schema_linking import parse_linker_response, add_pk_fk_columns
from schema_utils import get_db_info, obtain_db_details, sample_table_values


def test_parse_clean_json():
    r = '{"tables": ["frpm"], "columns": {"frpm": ["CDSCode", "County Name"]}}'
    d = parse_linker_response(r)
    assert d["tables"] == ["frpm"]
    assert d["columns"]["frpm"] == ["CDSCode", "County Name"]
    print("PASS: clean JSON parses")


def test_parse_json_in_code_block():
    r = '```json\n{"tables": ["frpm"], "columns": {"frpm": ["CDSCode"]}}\n```'
    d = parse_linker_response(r)
    assert d["tables"] == ["frpm"]
    print("PASS: fenced ```json``` block parses")


def test_parse_json_with_thinking():
    r = '<think>Let me look at the schema...</think>\n{"tables": ["frpm"], "columns": {"frpm": ["a"]}}'
    d = parse_linker_response(r)
    assert d["tables"] == ["frpm"]
    print("PASS: thinking tokens stripped")


def test_parse_malformed_returns_empty():
    r = "I cannot help with this"
    d = parse_linker_response(r)
    assert d == {}, f"got {d!r}"
    print("PASS: malformed returns empty")


def test_pk_fk_auto_inclusion():
    db_info = get_db_info("california_schools")
    # Filter to just frpm.County Name (missing CDSCode which is PK + FK)
    column_filter = {"frpm": {"County Name"}}
    augmented = add_pk_fk_columns(db_info, column_filter)
    assert "CDSCode" in augmented["frpm"], f"PK CDSCode should auto-add, got {augmented['frpm']}"
    print(f"PASS: PK/FK auto-added — frpm now has {augmented['frpm']}")


def test_filtered_schema_is_smaller():
    db_path = r"E:\fiverr\uni project\Alpha-SQL\data\bird\dev\dev_databases\california_schools\california_schools.sqlite"
    db_info = get_db_info("california_schools")
    sampled = sample_table_values(db_path, db_info["table_names_original"], 2)

    # Full schema
    full = obtain_db_details(
        db_info, "bird", sampled, {}, "", "dev",
        "test question", column_filter=None,
    )
    # Filtered to 2 columns in frpm
    filtered = obtain_db_details(
        db_info, "bird", sampled, {}, "", "dev",
        "test question",
        column_filter={"frpm": {"CDSCode", "County Name"}},
    )
    print(f"Full schema    : {len(full)} chars")
    print(f"Filtered schema: {len(filtered)} chars")
    assert len(filtered) < len(full) / 3, "filtered should be much smaller"
    assert "satscores" not in filtered, "should drop tables not in filter"
    assert "schools" not in filtered or "CREATE TABLE schools" not in filtered, "should drop schools table"
    assert "CDSCode" in filtered, "filter columns should remain"
    print("PASS: filtered schema is smaller, drops unwanted tables/columns")


if __name__ == "__main__":
    test_parse_clean_json()
    test_parse_json_in_code_block()
    test_parse_json_with_thinking()
    test_parse_malformed_returns_empty()
    test_pk_fk_auto_inclusion()
    test_filtered_schema_is_smaller()
    print("\nAll schema-linking unit tests passed.")
