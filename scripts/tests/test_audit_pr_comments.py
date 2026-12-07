"""Unit tests for audit_pr_comments script.

Verifies detection of pending reviews, recommended changes in review bodies,
and inline comments from GitHub Copilot.
"""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

from scripts.validation.audit_pr_comments import (
    _is_graphql_transient_error,
    _parse_github_repo_from_remote,
    audit_pull_request,
    fetch_inline_comments,
    fetch_pr_overview,
    get_current_pr_number,
    is_ai_reviewer_user,
    is_coderabbit_user,
    is_copilot_user,
    parse_cli_args,
    parse_cli_options,
    run_command,
)
from scripts.validation.audit_pr_comments import (
    main as audit_main,
)


class TestAuditPRComments(unittest.TestCase):
    """Test suite for audit_pr_comments functions."""

    def test_is_copilot_user(self):
        """Test identification of Copilot reviewer logins."""
        self.assertTrue(is_copilot_user({"login": "copilot-pull-request-reviewer"}))
        self.assertTrue(is_copilot_user({"login": "copilot-pull-request-reviewer[bot]"}))
        self.assertTrue(is_copilot_user({"login": "github-copilot[bot]"}))
        self.assertTrue(is_copilot_user({"login": "Copilot"}))

        self.assertFalse(is_copilot_user({"login": "vvChu"}))
        self.assertFalse(is_copilot_user({"login": "octocat"}))
        self.assertFalse(is_copilot_user(None))
        self.assertFalse(is_copilot_user({}))

    def test_get_current_pr_number_from_cli_args(self):
        """Test parsing PR number from various CLI arguments."""
        with patch("sys.argv", ["audit_pr_comments.py", "241"]):
            self.assertEqual(get_current_pr_number(), 241)

        with patch("sys.argv", ["audit_pr_comments.py", "--pr=240"]):
            self.assertEqual(get_current_pr_number(), 240)

        with patch("sys.argv", ["audit_pr_comments.py", "--pr", "239"]):
            self.assertEqual(get_current_pr_number(), 239)

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_pending_review(self, mock_overview, mock_inline):
        """Test that pending review request from Copilot returns exit code 2."""
        mock_overview.return_value = {
            "reviewRequests": [{"login": "copilot-pull-request-reviewer"}],
            "reviews": [],
            "comments": [],
        }
        mock_inline.return_value = []

        code, res = audit_pull_request(100)
        self.assertEqual(code, 2)
        self.assertEqual(res["status"], "PENDING")

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_changes_recommended(self, mock_overview, mock_inline):
        """Test that review with 'Changes recommended' returns exit code 1."""
        mock_overview.return_value = {
            "reviewRequests": [],
            "reviews": [
                {
                    "id": "PRR_1",
                    "author": {"login": "copilot-pull-request-reviewer"},
                    "state": "COMMENTED",
                    "body": "### 🟡 Changes recommended\n\nPlease fix the path.",
                }
            ],
            "comments": [],
        }
        mock_inline.return_value = []

        code, res = audit_pull_request(101)
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "CHANGES_RECOMMENDED")
        self.assertEqual(len(res["review_issues"]), 1)

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_inline_comments(self, mock_overview, mock_inline):
        """Test that inline comments from Copilot trigger exit code 1."""
        mock_overview.return_value = {
            "reviewRequests": [],
            "reviews": [],
            "comments": [],
        }
        mock_inline.return_value = [
            {
                "id": "12345",
                "user": {"login": "copilot-pull-request-reviewer[bot]"},
                "path": "test.py",
                "line": 10,
                "body": "Potential bug here.",
            }
        ]

        code, res = audit_pull_request(102)
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "CHANGES_RECOMMENDED")
        self.assertEqual(len(res["inline_issues"]), 1)

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_pr_comments(self, mock_overview, mock_inline):
        """Test that top-level conversation comments from Copilot trigger exit code 1."""
        mock_overview.return_value = {
            "reviewRequests": [],
            "reviews": [],
            "comments": [
                {
                    "id": "conv_123",
                    "author": {"login": "copilot-pull-request-reviewer"},
                    "body": "Please address this PR conversation note.",
                }
            ],
        }
        mock_inline.return_value = []

        code, res = audit_pull_request(104)
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "CHANGES_RECOMMENDED")
        self.assertEqual(len(res["pr_comment_issues"]), 1)

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_clean(self, mock_overview, mock_inline):
        """Test that clean Copilot review returns exit code 0."""
        mock_overview.return_value = {
            "reviewRequests": [],
            "reviews": [
                {
                    "id": "PRR_2",
                    "author": {"login": "copilot-pull-request-reviewer"},
                    "state": "APPROVED",
                    "body": "Looks good to me!",
                }
            ],
            "comments": [],
        }
        mock_inline.return_value = []

        code, res = audit_pull_request(103)
        self.assertEqual(code, 0)
        self.assertEqual(res["status"], "CLEAN")

    @patch("scripts.validation.audit_pr_comments.run_command")
    def test_fetch_inline_comments_pagination_and_placeholder(self, mock_run):
        """Test that fetch_inline_comments uses repos/:owner/:repo and --paginate."""
        mock_run.return_value = '[{"id": 1, "body": "test"}]'
        comments = fetch_inline_comments(42)
        self.assertEqual(len(comments), 1)
        cmd_called = mock_run.call_args[0][0]
        self.assertIn("--paginate", cmd_called)
        self.assertIn("repos/:owner/:repo/pulls/42/comments", cmd_called)

    def test_parse_cli_args_variants_and_fail_closed_validation(self):
        """Verify --repo / -R parsing and fail-closed ValueError on invalid CLI flags."""
        self.assertEqual(
            parse_cli_args(["--repo", "vvChu/ccba-agent-platform", "--pr", "770"]),
            (770, "vvChu/ccba-agent-platform"),
        )
        self.assertEqual(
            parse_cli_args(["-R=vvChu/ccba-agent-platform", "770"]),
            (770, "vvChu/ccba-agent-platform"),
        )
        self.assertEqual(
            parse_cli_args(["-R", "vvChu/idop-ccba-way"]), (None, "vvChu/idop-ccba-way")
        )
        for bad_argv in (
            ["--pr", "0"],
            ["--pr=-3"],
            ["--pr", "abc"],
            ["--repo", "badslug"],
            ["--repo"],
            ["--unknown-flag"],
            ["770", "771"],
        ):
            with self.subTest(bad_argv=bad_argv), self.assertRaises(ValueError):
                parse_cli_args(bad_argv)

    @patch(
        "scripts.validation.audit_pr_comments.subprocess.run",
        side_effect=FileNotFoundError("no gh"),
    )
    def test_run_command_wraps_missing_gh_binary(self, _mock_sub):
        """Missing gh executable must raise RuntimeError rather than propagating OSError."""
        with self.assertRaises(RuntimeError):
            run_command(["gh", "pr", "view"])

    @patch("scripts.validation.audit_pr_comments.run_command")
    def test_get_current_pr_number_distinguishes_no_pr_from_repo_or_api_errors(self, mock_run):
        """Return 0 only when --pr absent, repo empty, and gh reports 'no pull requests found'."""
        mock_run.side_effect = RuntimeError(
            'Command gh failed: no pull requests found for branch "main"'
        )
        with patch("sys.argv", ["audit_pr_comments.py"]):
            self.assertEqual(get_current_pr_number(), 0)

        with (
            patch("sys.argv", ["audit_pr_comments.py", "--repo", "vvChu/ccba-agent-platform"]),
            self.assertRaises(RuntimeError),
        ):
            get_current_pr_number()

        mock_run.side_effect = RuntimeError("Command gh failed: HTTP 404: Not Found")
        with patch("sys.argv", ["audit_pr_comments.py"]), self.assertRaises(RuntimeError):
            get_current_pr_number()

    @patch("scripts.validation.audit_pr_comments.run_command")
    def test_cross_repo_fetch_and_paginated_concatenation(self, mock_run):
        """Cross-repo fetches pass --repo / unencoded repos/<repo> and flatten concatenated pages."""
        mock_run.return_value = '{"reviewRequests": [], "reviews": [], "comments": []}'
        fetch_pr_overview(770, repo="vvChu/ccba-agent-platform")
        self.assertEqual(
            mock_run.call_args[0][0][:5],
            ["gh", "pr", "view", "770", "--repo"],
        )
        self.assertEqual(mock_run.call_args[0][0][5], "vvChu/ccba-agent-platform")

        mock_run.return_value = '[{"id": 1, "body": "p1"}]\n[{"id": 2, "body": "p2"}]'
        comments = fetch_inline_comments(770, repo="vvChu/ccba-agent-platform")
        self.assertEqual([c["id"] for c in comments], [1, 2])
        self.assertIn(
            "repos/vvChu/ccba-agent-platform/pulls/770/comments", mock_run.call_args[0][0]
        )

        mock_run.return_value = '[[{"id": 1}]]'
        with self.assertRaises(RuntimeError):
            fetch_inline_comments(770, repo="vvChu/ccba-agent-platform")

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_fail_closed_and_pending_short_circuit(self, mock_ov, mock_in):
        """Fetch errors yield (1, FETCH_ERROR) and pending review returns 2 before inline fetch."""
        mock_ov.side_effect = RuntimeError("HTTP 404")
        code, res = audit_pull_request(999999, repo="vvChu/ccba-agent-platform")
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "FETCH_ERROR")

        mock_ov.side_effect = None
        mock_ov.return_value = {"reviewRequests": [{"login": "copilot-pull-request-reviewer"}]}
        code, res = audit_pull_request(770, repo="vvChu/ccba-agent-platform")
        self.assertEqual(code, 2)
        self.assertEqual(res["status"], "PENDING")
        mock_in.assert_not_called()

        with (
            patch("sys.argv", ["audit_pr_comments.py", "--pr", "0"]),
            self.assertRaises(SystemExit) as cm,
        ):
            audit_main()
        self.assertEqual(cm.exception.code, 1)

    def test_is_coderabbit_and_ai_reviewer_user(self):
        """Test CodeRabbit and combined AI reviewer user detection."""
        self.assertTrue(is_coderabbit_user({"login": "coderabbitai[bot]"}))
        self.assertTrue(is_coderabbit_user({"login": "coderabbitai"}))
        self.assertFalse(is_coderabbit_user({"login": "copilot-pull-request-reviewer"}))
        self.assertTrue(is_ai_reviewer_user({"login": "coderabbitai[bot]"}))
        self.assertTrue(is_ai_reviewer_user({"login": "copilot-pull-request-reviewer"}))
        self.assertFalse(is_ai_reviewer_user({"login": "vvChu"}))

    def test_parse_cli_options_require_review_keeps_legacy_parse_cli_args(self):
        """parse_cli_options supports --require-review while parse_cli_args stays strict 2-tuple."""
        self.assertEqual(
            parse_cli_options(
                ["--pr", "902", "--repo", "vvChu/ccba-agent-platform", "--require-review"]
            ),
            (902, "vvChu/ccba-agent-platform", True),
        )
        self.assertEqual(parse_cli_options(["--pr", "902"]), (902, None, False))
        with self.assertRaises(ValueError):
            parse_cli_args(["--pr", "902", "--require-review"])

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_coderabbit_summary_and_actionable_variants(self, mock_ov, mock_in):
        """COND-07: benign CodeRabbit summary is CLEAN, but summary with Actionable>=1 fails unless resolved."""
        mock_in.return_value = []
        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [
                {
                    "id": "CR_REV_0",
                    "author": {"login": "coderabbitai[bot]"},
                    "state": "COMMENTED",
                    "body": "Actionable comments posted: 0\n\nLooks clean.",
                }
            ],
            "comments": [
                {
                    "id": "CR_SUM_BENIGN",
                    "user": {"login": "coderabbitai[bot]"},
                    "body": "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n<!-- walkthrough_start -->\nSummary",
                }
            ],
        }
        code, res = audit_pull_request(910)
        self.assertEqual(code, 0)
        self.assertEqual(res["status"], "CLEAN")
        self.assertEqual(res["pr_comments_count"], 1)

        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [],
            "comments": [
                {
                    "id": "CR_SUM_ACT_911",
                    "user": {"login": "coderabbitai[bot]"},
                    "body": (
                        "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n"
                        "<!-- walkthrough_start -->\nActionable comments posted: 2\nFix null guard."
                    ),
                }
            ],
        }
        code, res = audit_pull_request(911)
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "CHANGES_RECOMMENDED")
        self.assertEqual(len(res["pr_comment_issues"]), 1)

        with patch(
            "scripts.validation.audit_pr_comments.check_if_resolved_in_code_or_walkthrough",
            return_value=True,
        ):
            code, res = audit_pull_request(911)
        self.assertEqual(code, 0)
        self.assertEqual(res["status"], "CLEAN")

        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [
                {
                    "id": "CR_REV_2",
                    "author": {"login": "coderabbitai[bot]"},
                    "state": "COMMENTED",
                    "body": "Actionable comments posted: 2\n\nPlease fix issue.",
                }
            ],
            "comments": [],
        }
        code, res = audit_pull_request(912)
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "CHANGES_RECOMMENDED")

        mock_ov.return_value = {"reviewRequests": [], "reviews": [], "comments": []}
        mock_in.return_value = [
            {
                "id": "CR_INL_1",
                "user": {"login": "coderabbitai[bot]"},
                "path": "scripts/foo.py",
                "line": 12,
                "body": "Missing error check.",
            }
        ]
        code, res = audit_pull_request(913)
        self.assertEqual(code, 1)
        self.assertEqual(len(res["inline_issues"]), 1)

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments")
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_no_ai_review_advisory_and_strict(self, mock_ov, mock_in):
        """Zero AI comments/reviews yields NO_AI_REVIEW: exit 0 default, exit 3 with --require-review, [WARN] stderr."""
        mock_ov.return_value = {"reviewRequests": [], "reviews": [], "comments": []}
        mock_in.return_value = []

        code, res = audit_pull_request(902)
        self.assertEqual(code, 0)
        self.assertEqual(res["status"], "NO_AI_REVIEW")

        code_strict, res_strict = audit_pull_request(902, require_review=True)
        self.assertEqual(code_strict, 3)
        self.assertEqual(res_strict["status"], "NO_AI_REVIEW")

        stderr_buf = io.StringIO()
        stdout_buf = io.StringIO()
        with (
            patch("sys.argv", ["audit_pr_comments.py", "--pr", "902"]),
            patch("sys.stderr", stderr_buf),
            patch("sys.stdout", stdout_buf),
            self.assertRaises(SystemExit) as cm_default,
        ):
            audit_main()
        self.assertEqual(cm_default.exception.code, 0)
        self.assertIn("[WARN]", stderr_buf.getvalue())
        self.assertNotIn("[OK]", stdout_buf.getvalue())

        stderr_strict = io.StringIO()
        with (
            patch("sys.argv", ["audit_pr_comments.py", "--pr", "902", "--require-review"]),
            patch("sys.stderr", stderr_strict),
            self.assertRaises(SystemExit) as cm_strict,
        ):
            audit_main()
        self.assertEqual(cm_strict.exception.code, 3)
        self.assertIn("[WARN]", stderr_strict.getvalue())

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments", return_value=[])
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_coderabbit_command_reply_benign_and_fail_closed(
        self, mock_ov, _mock_in
    ):
        """Command-ack reply is CLEAN unless actionable>=1; plain reply fails closed."""
        base_ack = (
            "<!-- This is an auto-generated reply by CodeRabbit -->\n"
            "<!-- CodeRabbit review command invocation: v2:abc -->\nReview finished."
        )
        cases = [
            ("CR_ACK_CLEAN", base_ack, 0, "CLEAN"),
            ("CR_ACK_ACT", f"{base_ack}\nActionable comments posted: 1", 1, "CHANGES_RECOMMENDED"),
            (
                "CR_PLAIN_REPLY",
                "<!-- This is an auto-generated reply by CodeRabbit -->\nHere is a bug in line 10.",
                1,
                "CHANGES_RECOMMENDED",
            ),
        ]
        for cid, body, expected_code, expected_status in cases:
            with self.subTest(cid=cid):
                mock_ov.return_value = {
                    "reviewRequests": [],
                    "reviews": [],
                    "comments": [{"id": cid, "user": {"login": "coderabbitai"}, "body": body}],
                }
                code, res = audit_pull_request(906)
                self.assertEqual(code, expected_code)
                self.assertEqual(res["status"], expected_status)

    @patch("scripts.validation.audit_pr_comments.fetch_inline_comments", return_value=[])
    @patch("scripts.validation.audit_pr_comments.fetch_pr_overview")
    def test_audit_pull_request_coderabbit_skip_review_false_green_variants(
        self, mock_ov, _mock_in
    ):
        """Pure <10-star skip-review yields NO_AI_REVIEW (0/3); walkthrough/review/actionable behave safely."""
        skip_body = (
            "<!-- coderabbit-ai-generated:v1 -->\n"
            "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n"
            "<!-- This is an auto-generated comment: skip review by coderabbit.ai -->\n"
            "This repository does not receive automatic reviews because it has fewer than 10 stars."
        )
        # 1. Pure dual-marker skip-review -> NO_AI_REVIEW (exit 0 default, exit 3 strict, hint included)
        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [],
            "comments": [
                {"id": "CR_SKIP_1", "user": {"login": "coderabbitai[bot]"}, "body": skip_body}
            ],
        }
        code, res = audit_pull_request(929)
        self.assertEqual(code, 0)
        self.assertEqual(res["status"], "NO_AI_REVIEW")
        self.assertEqual(res["pr_comments_count"], 0)
        self.assertIn("@coderabbitai review", res["message"])

        code_strict, res_strict = audit_pull_request(929, require_review=True)
        self.assertEqual(code_strict, 3)
        self.assertEqual(res_strict["status"], "NO_AI_REVIEW")

        # 2. Skip-review + separate real walkthrough -> CLEAN (count == 1)
        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [],
            "comments": [
                {"id": "CR_SKIP_1", "user": {"login": "coderabbitai[bot]"}, "body": skip_body},
                {
                    "id": "CR_WT_1",
                    "user": {"login": "coderabbitai[bot]"},
                    "body": "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n<!-- walkthrough_start -->\nSummary",
                },
            ],
        }
        code_wt, res_wt = audit_pull_request(929)
        self.assertEqual(code_wt, 0)
        self.assertEqual(res_wt["status"], "CLEAN")
        self.assertEqual(res_wt["pr_comments_count"], 1)

        # 3. Skip-review + real clean top-level review -> CLEAN (reviews_count == 1)
        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [
                {
                    "id": "CR_REV_CLEAN",
                    "author": {"login": "coderabbitai[bot]"},
                    "state": "COMMENTED",
                    "body": "Actionable comments posted: 0\nClean.",
                }
            ],
            "comments": [
                {"id": "CR_SKIP_1", "user": {"login": "coderabbitai[bot]"}, "body": skip_body}
            ],
        }
        code_rev, res_rev = audit_pull_request(929)
        self.assertEqual(code_rev, 0)
        self.assertEqual(res_rev["status"], "CLEAN")
        self.assertEqual(res_rev["reviews_count"], 1)
        self.assertEqual(res_rev["pr_comments_count"], 0)

        # 4. Skip-review marker combined with Actionable >= 1 -> fail-closed CHANGES_RECOMMENDED
        mock_ov.return_value = {
            "reviewRequests": [],
            "reviews": [],
            "comments": [
                {
                    "id": "CR_SKIP_ACT",
                    "user": {"login": "coderabbitai[bot]"},
                    "body": f"{skip_body}\nActionable comments posted: 1\nNull bug.",
                }
            ],
        }
        code_act, res_act = audit_pull_request(929)
        self.assertEqual(code_act, 1)
        self.assertEqual(res_act["status"], "CHANGES_RECOMMENDED")

    def test_cli_help_flags_exit_zero_and_print_usage(self):
        """-h and --help print usage and exit 0, while '--pr --help' fails closed."""
        for flag_argv in (
            ["audit_pr_comments.py", "--help"],
            ["audit_pr_comments.py", "-h"],
            ["audit_pr_comments.py", "--pr", "123", "--help"],
        ):
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with (
                self.subTest(argv=flag_argv),
                patch("sys.argv", flag_argv),
                patch("sys.stdout", stdout_buf),
                patch("sys.stderr", stderr_buf),
                self.assertRaises(SystemExit) as cm,
            ):
                audit_main()
            self.assertEqual(cm.exception.code, 0)
            self.assertIn("usage: audit_pr_comments.py", stdout_buf.getvalue())
            self.assertIn("--require-review", stdout_buf.getvalue())
            self.assertIn("exit codes:", stdout_buf.getvalue())
            self.assertEqual(stderr_buf.getvalue(), "")

        with self.assertRaises(ValueError):
            parse_cli_options(["--pr", "--help"])

    def test_parse_github_repo_from_remote_variants(self):
        """Extract owner/repo from HTTPS/SSH GitHub remotes and fail closed on invalid URLs."""
        valid = [
            "https://github.com/vvChu/ccba-agent-platform.git",
            "https://github.com/vvChu/ccba-agent-platform.GIT",
            "https://github.com/vvChu/ccba-agent-platform.GIT/",
            "https://github.com/vvChu/ccba-agent-platform",
            "https://github.com/vvChu/ccba-agent-platform/",
            "git@github.com:vvChu/ccba-agent-platform.git",
            "git@github.com:vvChu/ccba-agent-platform.Git",
            "ssh://git@github.com/vvChu/ccba-agent-platform.git",
        ]
        for url in valid:
            with self.subTest(url=url):
                self.assertEqual(_parse_github_repo_from_remote(url), "vvChu/ccba-agent-platform")

        for bad_url in ("", "https://gitlab.com/vvChu/repo.git", "https://github.com/onlyowner"):
            with self.subTest(bad_url=bad_url), self.assertRaises(RuntimeError):
                _parse_github_repo_from_remote(bad_url)

    def test_is_graphql_transient_error_precision(self):
        """Transient error matcher triggers on 502/503/504/gateway timeouts, not PR #504 or 404."""
        self.assertTrue(_is_graphql_transient_error(RuntimeError("HTTP 504: Gateway Timeout")))
        self.assertTrue(_is_graphql_transient_error(RuntimeError("HTTP 502 Bad Gateway")))
        self.assertTrue(_is_graphql_transient_error(RuntimeError("GraphQL request timeout")))
        self.assertFalse(_is_graphql_transient_error(RuntimeError("HTTP 404: Not Found")))
        self.assertFalse(_is_graphql_transient_error(RuntimeError("PR #504 not found")))

    @patch("scripts.validation.audit_pr_comments.run_command")
    def test_get_current_pr_number_graphql_504_rest_fallback(self, mock_run):
        """Fallback to REST pulls endpoint on GraphQL 504 and URL-encode slashes in branch."""
        calls: list[list[str]] = []

        def side_effect(cmd: list[str]) -> str:
            calls.append(cmd)
            if cmd[:3] == ["gh", "pr", "view"]:
                raise RuntimeError("Command gh failed: HTTP 504: Gateway Timeout")
            if cmd == ["git", "branch", "--show-current"]:
                return "fix/issue-943-rest"
            if cmd == ["git", "remote", "get-url", "origin"]:
                return "https://github.com/vvChu/ccba-agent-platform.git"
            if cmd[:3] == ["gh", "api", "--paginate"]:
                return '[{"number": 943}]'
            raise AssertionError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect
        with patch("sys.argv", ["audit_pr_comments.py"]):
            self.assertEqual(get_current_pr_number(), 943)
        self.assertIn(
            "repos/vvChu/ccba-agent-platform/pulls?state=open&head=vvChu:fix%2Fissue-943-rest",
            calls[-1],
        )

        # Empty REST result -> 0 without --repo, RuntimeError with --repo
        def empty_rest(cmd: list[str]) -> str:
            if cmd[:3] == ["gh", "pr", "view"]:
                raise RuntimeError("HTTP 504: Gateway Timeout")
            if cmd == ["git", "branch", "--show-current"]:
                return "main"
            if cmd == ["git", "remote", "get-url", "origin"]:
                return "git@github.com:vvChu/ccba-agent-platform.git"
            return "[]"

        mock_run.side_effect = empty_rest
        with patch("sys.argv", ["audit_pr_comments.py"]):
            self.assertEqual(get_current_pr_number(), 0)
        with (
            patch("sys.argv", ["audit_pr_comments.py", "--repo", "vvChu/ccba-agent-platform"]),
            self.assertRaises(RuntimeError),
        ):
            get_current_pr_number()

        # Detached HEAD -> fail closed RuntimeError
        def detached_head(cmd: list[str]) -> str:
            if cmd[:3] == ["gh", "pr", "view"]:
                raise RuntimeError("HTTP 504: Gateway Timeout")
            if cmd == ["git", "branch", "--show-current"]:
                return ""
            raise AssertionError(f"Should not reach {cmd}")

        mock_run.side_effect = detached_head
        with patch("sys.argv", ["audit_pr_comments.py"]), self.assertRaises(RuntimeError):
            get_current_pr_number()

        # Non-transient error -> do not fall back to git/REST
        mock_run.side_effect = RuntimeError("Command gh failed: PR #504 not found")
        with patch("sys.argv", ["audit_pr_comments.py"]), self.assertRaises(RuntimeError):
            get_current_pr_number()
        self.assertEqual(mock_run.call_args[0][0][:3], ["gh", "pr", "view"])

    @patch("scripts.validation.audit_pr_comments.run_command")
    def test_fetch_pr_overview_graphql_504_rest_fallback_and_audit(self, mock_run):
        """fetch_pr_overview falls back to REST endpoints on 504 and integrates with audit_pull_request."""

        def rest_clean(cmd: list[str]) -> str:
            if cmd[:3] == ["gh", "pr", "view"]:
                raise RuntimeError("Command gh failed: HTTP 504: Gateway Timeout")
            if cmd == ["gh", "api", "repos/:owner/:repo/pulls/943"]:
                return '{"number": 943, "state": "open", "title": "Fix 504", "requested_reviewers": []}'
            if cmd == ["gh", "api", "--paginate", "repos/:owner/:repo/pulls/943/reviews"]:
                return '[{"id": 1, "user": {"login": "coderabbitai[bot]"}, "state": "COMMENTED", "body": "Actionable comments posted: 0"}]'
            if cmd == ["gh", "api", "--paginate", "repos/:owner/:repo/issues/943/comments"]:
                return "[]"
            if cmd == ["gh", "api", "--paginate", "repos/:owner/:repo/pulls/943/comments"]:
                return "[]"
            raise AssertionError(f"Unexpected command: {cmd}")

        mock_run.side_effect = rest_clean
        code, res = audit_pull_request(943)
        self.assertEqual(code, 0)
        self.assertEqual(res["status"], "CLEAN")
        self.assertEqual(res["reviews_count"], 1)

        def rest_pending(cmd: list[str]) -> str:
            if cmd[:3] == ["gh", "pr", "view"]:
                raise RuntimeError("HTTP 504: Gateway Timeout")
            if cmd == ["gh", "api", "repos/vvChu/idop-ccba-way/pulls/77"]:
                return (
                    '{"number": 77, "state": "open", "title": "Wave 13", '
                    '"requested_reviewers": [{"login": "copilot-pull-request-reviewer"}]}'
                )
            if cmd == ["gh", "api", "--paginate", "repos/vvChu/idop-ccba-way/pulls/77/reviews"]:
                return "[]"
            if cmd == ["gh", "api", "--paginate", "repos/vvChu/idop-ccba-way/issues/77/comments"]:
                return "[]"
            raise AssertionError(f"Unexpected command: {cmd}")

        mock_run.side_effect = rest_pending
        code_p, res_p = audit_pull_request(77, repo="vvChu/idop-ccba-way")
        self.assertEqual(code_p, 2)
        self.assertEqual(res_p["status"], "PENDING")

    @patch("scripts.validation.audit_pr_comments.run_command")
    def test_ascii_digit_enforcement_and_repo_slug_traversal_rejection(self, mock_run):
        """Reject Unicode superscript/non-ASCII digits in PR numbers and path-traversal repo slugs."""
        # 1. Superscript '²' must raise structured ValueError (not raw int() literal error)
        with self.assertRaisesRegex(ValueError, "expected a positive integer"):
            parse_cli_options(["--pr", "²"])

        # 2. Non-ASCII digits (Arabic-Indic '٢٤١') must be rejected
        with self.assertRaisesRegex(ValueError, "expected a positive integer"):
            parse_cli_options(["--pr", "٢٤١"])

        # 3. gh pr view returning '²' or '٢' must raise RuntimeError (not ValueError or int)
        for bad_gh_out in ("²", "٢"):
            mock_run.return_value = bad_gh_out
            with (
                self.subTest(bad_gh_out=bad_gh_out),
                patch("sys.argv", ["audit_pr_comments.py"]),
                self.assertRaises(RuntimeError),
            ):
                get_current_pr_number()

        # 4. Path traversal segments in --repo must be rejected fail-closed
        for bad_slug in ("../evil", "owner/..", "./.", "owner/.", "../.."):
            with self.subTest(bad_slug=bad_slug), self.assertRaises(ValueError):
                parse_cli_options(["--repo", bad_slug])

        # 5. Direct Python API audit_pull_request must also fail-closed on traversal repo & bool PR
        mock_run.reset_mock()
        code, res = audit_pull_request(123, repo="../evil")
        self.assertEqual(code, 1)
        self.assertEqual(res["status"], "FETCH_ERROR")
        mock_run.assert_not_called()

        code_b, res_b = audit_pull_request(True)  # type: ignore[arg-type]
        self.assertEqual(code_b, 1)
        self.assertEqual(res_b["status"], "FETCH_ERROR")
        mock_run.assert_not_called()

        # 6. Direct Python API get_current_pr_number & fetch_* must validate repo and PR number
        for bad_repo in ("../evil", "owner/..", ""):
            with (
                self.subTest(bad_repo=bad_repo),
                patch("sys.argv", ["audit_pr_comments.py"]),
                self.assertRaises(ValueError),
            ):
                get_current_pr_number(repo=bad_repo)
        with self.assertRaises(ValueError):
            get_current_pr_number(repo="../evil", pr_number=123)
        for bad_pr in (True, False, 0, -5):
            with self.subTest(bad_pr=bad_pr), self.assertRaises(ValueError):
                get_current_pr_number(pr_number=bad_pr)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            fetch_pr_overview(True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            fetch_inline_comments(True)  # type: ignore[arg-type]
        mock_run.assert_not_called()

        self.assertEqual(get_current_pr_number(repo="vvChu/ccba-agent-platform", pr_number=42), 42)
        mock_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
