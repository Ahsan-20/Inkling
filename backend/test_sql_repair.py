"""Unit tests for sql_repair module — no Ollama needed."""
from sql_repair import (
    _extract_aliases, _get_db_columns,
    repair_sql_schema, add_missing_backticks, repair_sql,
)

DB = r"E:\fiverr\uni project\Alpha-SQL\data\bird\dev\dev_databases\california_schools\california_schools.sqlite"


def test_extract_aliases_with_as():
    sql = "SELECT * FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode"
    a = _extract_aliases(sql)
    assert a.get("t1") == "frpm", f"got {a}"
    assert a.get("t2") == "schools", f"got {a}"
    assert a.get("frpm") == "frpm"  # bare table also acts as alias
    print("PASS: extract aliases with AS")


def test_extract_aliases_without_as():
    sql = "SELECT s.Phone FROM schools s INNER JOIN frpm f ON s.CDSCode = f.CDSCode"
    a = _extract_aliases(sql)
    assert a.get("s") == "schools", f"got {a}"
    assert a.get("f") == "frpm", f"got {a}"
    print("PASS: extract aliases without AS")


def test_repair_when_column_in_wrong_table():
    # frpm doesn't have MailStreet — schools does
    sql = "SELECT T1.MailStreet FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode"
    repaired = repair_sql_schema(sql, DB)
    # MailStreet should be rewritten to use T2 (schools)
    assert "T2.MailStreet" in repaired or "t2.MailStreet" in repaired or "t2.`MailStreet`" in repaired.lower(), \
        f"expected T2.MailStreet, got: {repaired}"
    print(f"PASS: repaired '{sql[:50]}...' -> includes T2.MailStreet")


def test_repair_leaves_correct_sql_alone():
    sql = "SELECT T2.Phone FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode"
    repaired = repair_sql_schema(sql, DB)
    assert "T2.Phone" in repaired, f"unchanged should still have T2.Phone, got: {repaired}"
    print("PASS: doesn't break correct SQL")


def test_add_missing_backticks_for_paren_column():
    sql = "SELECT Free Meal Count (K-12) FROM frpm"
    repaired = add_missing_backticks(sql, DB)
    assert "`Free Meal Count (K-12)`" in repaired, f"got: {repaired}"
    print("PASS: added backticks for `Free Meal Count (K-12)`")


def test_add_backticks_idempotent():
    sql = "SELECT `Free Meal Count (K-12)` FROM frpm"
    repaired = add_missing_backticks(sql, DB)
    # Should not add a second pair of backticks
    assert repaired.count("`Free Meal Count (K-12)`") == 1, f"got: {repaired}"
    print("PASS: idempotent — doesn't double-backtick")


def test_repair_full_pipeline():
    sql = "SELECT T1.MailStreet, Free Meal Count (K-12) FROM frpm T1 INNER JOIN schools T2 ON T1.CDSCode = T2.CDSCode"
    repaired = repair_sql(sql, DB)
    # Both repairs should apply
    assert "`Free Meal Count (K-12)`" in repaired
    print(f"PASS: full pipeline output:\n  {repaired}")


def test_backticks_safe_inside_strings():
    # If a string literal contains a column-name-like substring, we must NOT
    # add backticks inside the literal.
    sql = "SELECT * FROM frpm WHERE `District Name` = 'Educational Option Type for the school district'"
    repaired = add_missing_backticks(sql, DB)
    # The literal should remain unchanged
    assert "'Educational Option Type for the school district'" in repaired, \
        f"string literal got corrupted: {repaired}"
    print("PASS: string literals not corrupted by backtick repair")


def test_repair_doesnt_break_correct_complex_sql():
    sql = (
        "SELECT T2.MailStreet FROM frpm AS T1 "
        "INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode "
        "WHERE T1.`County Name` = 'Alameda' "
        "ORDER BY T1.`FRPM Count (K-12)` DESC LIMIT 1"
    )
    repaired = repair_sql(sql, DB)
    # Should not change correct refs; should not insert second backticks
    assert "T2.MailStreet" in repaired, f"lost MailStreet: {repaired}"
    assert "'Alameda'" in repaired, f"corrupted literal: {repaired}"
    assert repaired.count("`County Name`") == 1
    assert repaired.count("`FRPM Count (K-12)`") == 1
    print("PASS: complex correct SQL passes through untouched")


if __name__ == "__main__":
    test_extract_aliases_with_as()
    test_extract_aliases_without_as()
    test_repair_when_column_in_wrong_table()
    test_repair_leaves_correct_sql_alone()
    test_add_missing_backticks_for_paren_column()
    test_add_backticks_idempotent()
    test_repair_full_pipeline()
    test_backticks_safe_inside_strings()
    test_repair_doesnt_break_correct_complex_sql()
    print("\nAll sql_repair tests passed.")
