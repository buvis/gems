from __future__ import annotations

import os
import subprocess


class TestGitConfigIsolation:
    def test_git_never_reads_the_host_global_config(self) -> None:
        isolated = os.environ.get("GIT_CONFIG_GLOBAL")

        result = subprocess.run(  # fixed git argv, no shell, test-only
            ["git", "config", "--global", "--list", "--show-origin"],
            capture_output=True,
            text=True,
            check=True,
        )

        lines = result.stdout.splitlines()
        assert {line.split("\t", 1)[0] for line in lines} == {f"file:{isolated}"}
        assert sorted(line.split("\t", 1)[1] for line in lines) == [
            "commit.gpgsign=false",
            "init.defaultbranch=master",
            "tag.gpgsign=false",
            "user.email=test@example.invalid",
            "user.name=Test User",
        ]
        assert os.environ.get("GIT_CONFIG_NOSYSTEM") == "1"
