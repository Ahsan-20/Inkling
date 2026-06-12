"""Unit test for self-correction module — uses a mock generator, no Ollama needed."""
from self_correction import execute_check, generate_with_self_correction

DB = r"E:\fiverr\uni project\Alpha-SQL\data\bird\dev\dev_databases\california_schools\california_schools.sqlite"


def test_execute_check_valid_sql():
    err = execute_check(DB, "SELECT COUNT(*) FROM frpm")
    assert err == "", f"valid SQL should return empty, got: {err!r}"
    print("PASS: valid SQL returns empty error")


def test_execute_check_bad_column():
    err = execute_check(DB, "SELECT nonexistent_col FROM frpm")
    assert "no such column" in err.lower(), f"got: {err!r}"
    print("PASS: bad column triggers exec error")


def test_self_correction_no_retry_when_sql_works():
    # Mock generator always returns valid SQL
    def mock_gen(s, u):
        return "```sql\nSELECT COUNT(*) FROM frpm\n```"

    def mock_extract(t):
        import re
        m = re.findall(r"```sql\s*(.*?)\s*```", t, re.DOTALL)
        return m[-1].strip() if m else ""

    result = generate_with_self_correction(mock_gen, mock_extract, DB, "", "test")
    assert not result["retried"], f"should not retry on success, got retried={result['retried']}"
    assert result["sql"] == "SELECT COUNT(*) FROM frpm"
    print("PASS: no retry when SQL works on first try")


def test_self_correction_retries_on_bad_sql():
    # Mock generator returns bad SQL first, fixed SQL on retry
    calls = [0]
    def mock_gen(s, u):
        calls[0] += 1
        if calls[0] == 1:
            return "```sql\nSELECT bogus FROM frpm\n```"
        return "```sql\nSELECT CDSCode FROM frpm LIMIT 1\n```"

    def mock_extract(t):
        import re
        m = re.findall(r"```sql\s*(.*?)\s*```", t, re.DOTALL)
        return m[-1].strip() if m else ""

    result = generate_with_self_correction(mock_gen, mock_extract, DB, "", "test")
    assert result["retried"], f"should retry on error"
    assert len(result["attempts"]) == 2
    assert result["attempts"][0]["error"] != ""
    assert result["attempts"][1]["error"] == ""
    assert result["sql"] == "SELECT CDSCode FROM frpm LIMIT 1"
    print("PASS: retries once on bad SQL, succeeds on retry")


def test_self_correction_gives_up_after_max_retries():
    # Mock generator always returns bad SQL
    def mock_gen(s, u):
        return "```sql\nSELECT bogus FROM frpm\n```"

    def mock_extract(t):
        import re
        m = re.findall(r"```sql\s*(.*?)\s*```", t, re.DOTALL)
        return m[-1].strip() if m else ""

    result = generate_with_self_correction(mock_gen, mock_extract, DB, "", "test", max_retries=1)
    assert result["retried"], "should attempt retry"
    assert len(result["attempts"]) == 2, "1 retry = 2 total attempts"
    assert result["attempts"][1]["error"] != "", "still errored after retry"
    print("PASS: returns failed SQL gracefully after max retries")


if __name__ == "__main__":
    test_execute_check_valid_sql()
    test_execute_check_bad_column()
    test_self_correction_no_retry_when_sql_works()
    test_self_correction_retries_on_bad_sql()
    test_self_correction_gives_up_after_max_retries()
    print("\nAll self-correction unit tests passed.")
