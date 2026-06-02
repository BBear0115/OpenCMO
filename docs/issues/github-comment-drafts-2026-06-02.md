# GitHub Issue Evidence Comment Drafts

These drafts are prepared for OpenCMO-geo/OpenCMO issues #1-#11.
They have not been posted to GitHub automatically because external writes require explicit user authorization.

## Issue #1: Website hosting / WeCom / GEO attribution

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Website binding/update provenance, content versions, crawler/AI reference/website visit/WeCom lead attribution loop, next-step recommendation surfaces, and cross-account event rejection.

Targeted evidence: `tests/test_website_ops.py, tests/test_website_ops_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #2: Voice input and transcript structuring

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Voice entry, recording, real-time transcription feedback, structuring/done/failure states, transcript cleanup, no auto-send, manual edit/send, empty and overlong transcript rejection.

Targeted evidence: `tests/test_chat_voice.py, tests/test_ai_workbench_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #3: AI Workbench IA and composer

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: AI Workbench nav/IA, brand session ownership, removal of the middle history panel, default task entry, expert hover/selected states, composer controls, and real-brand-only dropdown.

Targeted evidence: `tests/test_ai_workbench_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #4: Skill publish/reference/management

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Skill catalog/detail/manifest, external reference contract, invoke contract, account-scoped prompts, disabled-skill behavior, management UI/API, and validation.

Targeted evidence: `tests/test_skills_api.py, tests/test_skills_ui_copy.py, tests/test_tool_imports.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #5: CLI access for AI agents

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Agent-friendly JSON output, capabilities/status/help, structured errors, env account fallback, inactive/free-trial plan gating, and paid settings copy.

Targeted evidence: `tests/test_cli_agent.py, tests/test_tool_imports.py, tests/test_settings_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #6: Current account identity visibility

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: TopBar/Sidebar/Settings display authenticated user/account data, role/email/account identity, and missing/unavailable fallback copy.

Targeted evidence: `tests/test_account_identity_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #7: Admin all-users pagination/search

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Recent-users to all-users entry, search, page size, previous/next paging, backend pagination/search/admin authorization and route contract.

Targeted evidence: `tests/test_admin_ui_copy.py, tests/test_admin_users.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #8: Website Ops agent naming

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: User-facing Website Ops agent name is unified as AI Website Agent / OpenCMO Website Ops Expert, with internal Hermes naming hidden or normalized.

Targeted evidence: `tests/test_website_ops_ui_copy.py, tests/test_website_ops.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #9: BYOK + Platform Credit model governance

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: BYOK/Platform Credit settings, plan-gated BYOK, account/mode/provider/status/token usage logging, failed provider logging, free quota blocking, platform model admin, and cross-account isolation.

Targeted evidence: `tests/test_llm.py, tests/test_llm_usage.py, tests/test_ai_models_api.py, tests/test_settings_multitenant.py, tests/test_settings_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #10: AI-native website continuous flow and CLI execution

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Continuous Website Agent conversation, image/file composer context, task/history surfaces, real bridge execution/review evidence chain, and approval fields.

Targeted evidence: `tests/test_website_ops.py, tests/test_website_ops_ui_copy.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.

## Issue #11: Website Ops false-success guard

Server-side verification update from Zhang Xiaojiang's hermes server.

Status: issue-targeted implementation and regression evidence is now present in `/root/OpenCMO`.

Coverage: Bridge success alone is insufficient; failed review marks the run failed and records no content or attribution artifacts.

Targeted evidence: `tests/test_website_ops.py`

Master issue-targeted suite:

```bash
python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py
```

Result: `143 passed, 7 warnings in 24.02s`

Verification matrix: `/root/OpenCMO/docs/issues/verification-2026-06-02.md` under `Master Issue-Targeted Verification Run` and `Issue Acceptance Matrix`.

Note: leaving this issue open for owner review unless explicitly authorized to close it.
