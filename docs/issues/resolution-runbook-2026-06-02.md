# OpenCMO Issue Resolution Runbook

Prepared on Zhang Xiaojiang's hermes server for `OpenCMO-geo/OpenCMO`.

## Current State

- Server project: `/root/OpenCMO`
- Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md`
- GitHub comment drafts: `/root/OpenCMO/docs/issues/github-comment-drafts-2026-06-02.md`
- Master issue-targeted suite: `143 passed, 7 warnings in 24.02s`
- GitHub issues #1-#11 are still OPEN until an authorized GitHub write is performed.

## Final Verification Command

```bash
cd /root/OpenCMO
.venv/bin/python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Expected latest result:

```text
143 passed, 7 warnings in 24.02s
```

## External Write Authorization Needed

Posting GitHub comments or closing issues is an external write action. It must only be done after explicit user authorization.

Suggested authorization wording:

```text
授权你将 hermes 上准备好的证据评论发布到 OpenCMO-geo/OpenCMO 的 #1-#11 issue，但先不要关闭。
```

For closing as well:

```text
授权你发布证据评论，并关闭 OpenCMO-geo/OpenCMO 的 #1-#11 issue。
```

## Safe Posting Plan

1. Re-run the final verification command above.
2. Confirm issue state:

```bash
gh issue list --repo OpenCMO-geo/OpenCMO --state open --limit 20
```

3. Post evidence comments using the prepared drafts in:

```text
/root/OpenCMO/docs/issues/github-comment-drafts-2026-06-02.md
```

4. If closing is authorized, close #1-#11 after comments are posted.

5. Re-check:

```bash
gh issue list --repo OpenCMO-geo/OpenCMO --state open --limit 20
gh issue list --repo OpenCMO-geo/OpenCMO --state closed --limit 20
```

## Completion Rule

The active goal should only be marked complete after:

- The server worktree evidence remains green.
- GitHub #1-#11 have either been closed, or the owner explicitly accepts the evidence as resolved while leaving them open.
- The final GitHub issue state is inspected after the external write.

## Prepared Automation Script

A helper script is available and defaults to dry-run:

```bash
cd /root/OpenCMO
python3 docs/issues/resolve_github_issues.py
```

After explicit authorization to post evidence comments:

```bash
cd /root/OpenCMO
python3 docs/issues/resolve_github_issues.py --post-comments
```

After explicit authorization to post comments and close issues:

```bash
cd /root/OpenCMO
python3 docs/issues/resolve_github_issues.py --post-comments --close-issues
```

Do not run the external write flags without explicit user authorization.
