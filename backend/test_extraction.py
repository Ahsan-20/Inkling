"""Sanity test for SQL extraction — verifies we match OmniSQL's parse_response()."""
from sql_utils import extract_sql_omnisql, extract_sql_raw


def test_omnisql_single_block():
    response = "Reasoning here\n```sql\nSELECT * FROM users\n```\nDone."
    result = extract_sql_omnisql(response)
    assert result == "SELECT * FROM users", f"got {result!r}"
    print("PASS: single block")


def test_omnisql_takes_last_block():
    """Their parse_response takes the LAST block, not first. Critical fix."""
    response = """Let me think...
```sql
SELECT broken FROM nowhere
```
Actually, the correct answer is:
```sql
SELECT name FROM users WHERE id = 1
```"""
    result = extract_sql_omnisql(response)
    assert result == "SELECT name FROM users WHERE id = 1", f"got {result!r}"
    print("PASS: takes LAST block (not first)")


def test_omnisql_no_match():
    response = "I don't know the answer."
    result = extract_sql_omnisql(response)
    assert result == "", f"got {result!r}"
    print("PASS: returns empty when no match")


def test_omnisql_case_sensitive():
    """Their pattern is case-sensitive — `SQL not `sql doesn't match."""
    response = "```SQL\nSELECT 1\n```"
    result = extract_sql_omnisql(response)
    assert result == "", f"got {result!r} — should be empty (case-sensitive)"
    print("PASS: case-sensitive `sql` requirement")


def test_qwen3_raw_sql():
    response = "SELECT name FROM users WHERE id = 1"
    result = extract_sql_raw(response)
    assert "SELECT name FROM users" in result, f"got {result!r}"
    print("PASS: raw SQL")


def test_qwen3_thinking_stripped():
    response = "<think>Let me reason...</think>\nSELECT * FROM t"
    result = extract_sql_raw(response)
    assert result == "SELECT * FROM t", f"got {result!r}"
    print("PASS: thinking tokens stripped")


if __name__ == "__main__":
    test_omnisql_single_block()
    test_omnisql_takes_last_block()
    test_omnisql_no_match()
    test_omnisql_case_sensitive()
    test_qwen3_raw_sql()
    test_qwen3_thinking_stripped()
    print("\nAll tests passed.")
