"""Emit the workflow summary without changing pytest's collection or order."""


def pytest_terminal_summary(terminalreporter, exitstatus):
    stats = terminalreporter.stats
    passed = len(stats.get("passed", [])) + len(stats.get("xpassed", []))
    failed = len(stats.get("failed", [])) + len(stats.get("error", []))
    skipped = len(stats.get("skipped", [])) + len(stats.get("xfailed", []))
    terminalreporter.write_line(f"PASS {passed} FAIL {failed} SKIP {skipped} EXIT {int(exitstatus)}")
