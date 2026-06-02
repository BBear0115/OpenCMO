# OpenCMO Official Issue Verification Matrix (Zhang Xiaojiang Server)

Date: 2026-06-02
Server: hermes / Zhang Xiaojiang server
Project path: /root/OpenCMO
Official repo checked with authenticated GitHub CLI: OpenCMO-geo/OpenCMO

## Current Official Issue State

`gh issue list --repo OpenCMO-geo/OpenCMO --state all --limit 200` shows #1-#11 only, all currently OPEN.

| Issue | State | Title | Current server evidence | Targeted verification |
| --- | --- | --- | --- | --- |
| #1 | OPEN | 官网托管、企业微信线索接入与 GEO 归因数据链路 | `website_ops_service`, `website_ops` storage, attribution routes, WeCom lead API, content version records, crawler/reference/visit attribution chain | `tests/test_website_ops.py`, `tests/test_website_ops_ui_copy.py` |
| #2 | OPEN | AI 对话输入框语音输入与结构化整理 | `frontend/src/components/chat/ChatInput.tsx`, `/chat/voice/structure` API | `tests/test_chat_voice.py`, `tests/test_ai_workbench_ui_copy.py` |
| #3 | OPEN | AI 工作台信息架构与新建对话交互 | AI 工作台/专家/品牌官网 nav labels, brand-space composer, expert/model/attachment/skill/voice/send controls | `tests/test_ai_workbench_ui_copy.py` |
| #4 | OPEN | Skill 发布、引用与后台管理能力 | `skills` router/API, `SkillsPage`, `skills.ts`, registry/tool imports | `tests/test_skills_api.py`, `tests/test_skills_ui_copy.py`, `tests/test_tool_imports.py` |
| #5 | OPEN | CLI 模式接入与 AI 智能体调用能力 | `src/opencmo/cli.py`, agent compatibility/tool import checks | `tests/test_cli_agent.py`, `tests/test_tool_imports.py` |
| #6 | OPEN | 登录后显式展示当前账号信息 | top bar/sidebar/settings account identity copy | `tests/test_account_identity_ui_copy.py` |
| #7 | OPEN | Admin 全部用户分页与搜索 | `storage.list_admin_users`, admin users route and frontend API/page | `tests/test_admin_users.py`, `tests/test_admin_ui_copy.py` |
| #8 | OPEN | 官网运营 Agent 名称与身份文案统一 | Website Ops page display normalization and business agent naming | `tests/test_website_ops_ui_copy.py`, `tests/test_website_ops.py` |
| #9 | OPEN | BYOK + 平台 Credit 模型治理 | model call mode, plan-gated BYOK, usage recording, AI models API/storage/failover | `tests/test_llm.py`, `tests/test_llm_usage.py`, `tests/test_llm_failover.py`, `tests/test_ai_models_api.py`, `tests/test_storage_ai_models.py`, `tests/test_trial_platform.py`, `tests/test_settings_multitenant.py` |
| #10 | OPEN | AI原生官网连续对话流与官网 CLI 真实执行链路 | continuous website conversation, history/task UI copy, action extraction/repair, bridge execution, review evidence, approval fields | `tests/test_website_ops.py`, `tests/test_website_ops_ui_copy.py` |
| #11 | OPEN | 官网运营 Agent 假成功 | update action success bound to bridge result + deterministic checks + reviewer; failed review marks run failed; evidence message shown | `tests/test_website_ops.py` |

## Fixes Applied In This Session

- `/root/OpenCMO/src/opencmo/llm.py:558-559`: fixed custom OpenAI-compatible client fallback key lookups by using string keys `"OPENAI_API_KEY"` and `"OPENAI_BASE_URL"` instead of undefined bare names.
- `/root/OpenCMO/tests/test_admin_users.py:22-32`: repaired invalid admin users test request construction and JSON decoding so #7 regression coverage can run.

## Targeted Tests Run

- Geo provider + admin users regression: `7 passed`
- Issue-related broad backend subset from earlier pass: `353 passed, 3 skipped, 7 warnings`
- UI/interaction issue subset: `59 passed`
- Skill/CLI/BYOK/account governance subset: `110 passed, 7 warnings`
- Frontend production build: `npm run build` passed (`built in 35.82s`, only chunk-size warnings)

## Remaining Completion Risk

The code/test evidence is strong for many acceptance items, but the official GitHub issues remain OPEN. Before claiming the whole objective complete, do at least one of:

1. Produce browser/runtime evidence for the broad interaction items (#1, #3, #10), especially history drawer behavior and visible conversation flow.
2. Add a GitHub issue comment per issue with the exact server commit/test evidence.
3. Close issues only after the owner accepts the evidence or after stronger end-to-end verification proves every acceptance checkbox.

The current state is therefore: implementation and targeted tests are progressing, but final goal completion is not yet proven.

## Runtime Evidence Added Later On 2026-06-02

Browser/runtime checks were run against the server frontend via SSH port forwarding.

- Production preview (`frontend npm run preview`, local tunnel `4173`) rendered `/console`, `/chat`, and `/website-ops` in Chinese after waiting for app data.
- `/console` visibly showed current account identity: `当前账号`, email, role, and account space, supporting #6.
- `/chat` visibly showed `AI 工作台`, brand-space selector, expert cards, model/skill/voice/send composer controls, supporting #2 and #3.
- `/website-ops` visibly showed `AI原生品牌官网`, tabs `总览 / OpenCMO 官网运营专家 / 生成运营 / 监控归因 / 运维回滚 / 自进化建议`, `历史任务`, `进行中 0`, continuous conversation messages, approval node copy, and real publish run records, supporting #1, #8, #10, and #11.
- Screenshots saved locally on the operator machine:
  - `/private/tmp/opencmo-runtime-console.png`
  - `/private/tmp/opencmo-runtime-chat.png`
  - `/private/tmp/opencmo-runtime-website_ops.png`
  - `/private/tmp/opencmo-runtime-website-ops-history.png`

A runtime gap was found during this check: the system `opencmo-web` process on port 8080 was an older global install and returned SPA HTML for `/api/v1/skills`. The current worktree app itself is correct: running the current worktree on port 8081 returned JSON for `/api/v1/skills` and `/api/v1/admin/users`.

Regression tests added to prevent this class of issue from being missed again:

- `tests/test_skills_api.py::test_skills_routes_are_registered_on_fastapi_app`
- `tests/test_admin_users.py::test_admin_users_route_is_registered_on_fastapi_app`

Verification run:

- `python -m pytest -q tests/test_skills_api.py tests/test_admin_users.py`
- Result: `15 passed, 6 warnings in 3.58s`

## Updated Remaining Completion Risk

The server worktree now has stronger runtime evidence for #1, #2, #3, #6, #8, #10, and #11, plus app-route regression coverage for #4 and #7. However, the official GitHub issues #1-#11 still remain OPEN. Completion still requires either closing those issues with evidence or obtaining owner acceptance that the server worktree evidence satisfies each issue.

## Frontend-File-Only Pass

After the user requested `只看前端文件，先不用截图前端`, further frontend verification avoided screenshots/browser checks and focused on source files plus frontend-focused tests.

Frontend fix applied:

- `frontend/src/pages/WebsiteOpsPage.tsx`
  - Updated Website Ops agent tab/conversation labels from only `OpenCMO 官网运营专家` to `AI官网智能体 · OpenCMO 官网运营专家`.
  - This keeps #8's business-facing identity while satisfying #10's explicit requirement that the top tab include `AI官网智能体`.
  - English copy mirrors this as `AI Website Agent · OpenCMO Website Ops Expert`.

Frontend test update:

- `tests/test_website_ops_ui_copy.py`
  - Updated the Website Ops copy assertion to require both AI-native label and business agent identity.
  - Kept the check that `Hermes` does not appear in user-facing Website Ops copy.

Frontend-only verification run:

- `python -m pytest -q tests/test_website_ops_ui_copy.py tests/test_ai_workbench_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_settings_ui_copy.py tests/test_skills_ui_copy.py`
- Result: `28 passed in 0.49s`

Frontend build:

- `cd frontend && npm run build`
- Result: passed, `✓ built in 38.11s`
- Remaining warning: existing Vite large chunk warning for graph/charts/app bundles.

## Frontend-File-Only Follow-Up

Additional frontend-source issue pass after continuing the no-screenshot constraint.

Frontend fix applied:

- `frontend/src/pages/SkillsPage.tsx`
  - Added a real Skill management enable/disable control using `updateSkillManagement`.
  - The control is gated by `selected.management.can_manage`, shows pending disabled state, and refreshes both the Skill catalog and manifest after success.
  - This closes a frontend surface gap for #4: the API management toggle existed, but the Skill page only showed management status without a page-level management action.
- `frontend/src/i18n/locales/zh.ts`
- `frontend/src/i18n/locales/en.ts`
  - Added localized management toggle labels.

Frontend test update:

- `tests/test_skills_ui_copy.py`
  - Added assertions that the Skill page imports and calls `updateSkillManagement`, exposes the management mutation button, refreshes catalog/manifest, and includes localized labels.

Frontend-only verification run:

- `python -m pytest -q tests/test_skills_ui_copy.py tests/test_settings_ui_copy.py tests/test_admin_ui_copy.py tests/test_website_ops_ui_copy.py tests/test_ai_workbench_ui_copy.py tests/test_account_identity_ui_copy.py`
- Result: `29 passed in 0.31s`

Frontend build:

- `cd frontend && npm run build`
- Result: passed, `✓ built in 34.00s`
- Remaining warning: existing Vite large chunk warning for graph/charts/app bundles.

## Frontend-File-Only Follow-Up: Website Ops Attachments

Additional no-screenshot frontend pass for issue #10.

Frontend fix applied:

- `frontend/src/pages/WebsiteOpsPage.tsx`
  - Added a general file attachment entry to the AI Website Agent composer, in addition to the existing image upload entry.
  - Added `ChatFileAttachment` state, file selection, removable attachment chips, and text-preview extraction for text/markdown/json/csv-like files.
  - Included file attachment metadata and text preview in the chat message context so the continuous agent conversation can receive both image and file inputs.
  - Cleared both image and file attachment state after a successful send.

Frontend test update:

- `tests/test_website_ops_ui_copy.py`
  - Expanded the Website Ops attachment assertion to require both image upload and general file upload in the AI Website Agent chat context.

Frontend-only verification run:

- `python -m pytest -q tests/test_website_ops_ui_copy.py tests/test_ai_workbench_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_settings_ui_copy.py tests/test_skills_ui_copy.py`
- Result: `29 passed in 0.32s`

Frontend build:

- `cd frontend && npm run build`
- Result: passed, `✓ built in 40.49s`
- Remaining warning: existing Vite large chunk warning for graph/charts/app bundles.

## Targeted Follow-Up: Website Ops False Success Guard

Additional issue-targeted pass for #10 and #11.

Test evidence added:

- `tests/test_website_ops.py`
  - Added `test_failed_update_review_does_not_record_content_or_attribution`.
  - This covers the false-success edge case where the website bridge reports success, but the post-update review rejects the result as unverifiable.
  - Expected behavior is now locked: the run remains `failed`, and no content version or attribution event is recorded for the unverified update.

Targeted verification:

- `python -m pytest -q tests/test_website_ops.py`
- Result: `29 passed in 6.48s`

Combined Website Ops issue verification:

- `python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py`
- Result: `39 passed in 6.13s`

This strengthens #11 evidence: bridge/API success alone is insufficient to produce completion records or attribution. Verified success must pass the review checks before update artifacts are recorded.

## Targeted Follow-Up: CLI Agent JSON Error Contract

Additional issue-targeted pass for #5.

Test evidence added:

- `tests/test_cli_agent.py`
  - Added help contract coverage: `opencmo agent help` returns one JSON object with usage and output contract.
  - Added missing/invalid account coverage: missing `--account-id` and non-numeric account ids return structured JSON errors.
  - Added unknown command coverage: unsupported agent commands return structured JSON with available commands.

Targeted verification:

- `python -m pytest -q tests/test_cli_agent.py`
- Result: `8 passed in 0.77s`

Combined #5 verification:

- `python -m pytest -q tests/test_cli_agent.py tests/test_tool_imports.py tests/test_settings_ui_copy.py`
- Result: `15 passed in 1.51s`

This strengthens #5 evidence that CLI mode is agent-friendly even on errors: commands return exactly one JSON object, include input/output contract details, and enforce account/plan boundaries.

## Targeted Follow-Up: Model Governance Provider Failure Logging

Additional issue-targeted pass for #9.

Test evidence added:

- `tests/test_llm_usage.py`
  - Added `test_chat_completion_messages_records_provider_failure_usage`.
  - This covers the provider failure path for BYOK mode: when the model provider call fails, the account-scoped LLM call log records `status=failed`, `mode=byok`, `provider_source=byok`, role/model id, and the provider error message.
  - The daily usage summary now has regression coverage for failed provider calls: `call_count=1`, `failed_count=1`, and `total_tokens=0`.

Targeted verification:

- `python -m pytest -q tests/test_llm_usage.py`
- Result: `7 passed in 1.03s`

Combined #9 verification:

- `python -m pytest -q tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py`
- Result: `55 passed, 7 warnings in 14.12s`

This strengthens #9 evidence for credential failure handling and per-account usage governance: provider errors are visible in account usage records instead of silently failing or bypassing the credit/usage dashboard.

## Targeted Follow-Up: Voice Input And AI Workbench Interaction Evidence

Additional issue-targeted pass for #2 and #3.

Test evidence added:

- `tests/test_chat_voice.py`
  - Added overlong transcript rejection coverage for `/api/v1/chat/voice/structure`.
  - This guards the voice structuring endpoint from accepting unbounded transcript payloads.
- `tests/test_ai_workbench_ui_copy.py`
  - Added ChatInput source coverage for voice cancellation, transcript reset, structured text returning to the composer, and manual-send gating after structuring.
  - This strengthens #2 evidence that structured voice text is put back into the input box and is not auto-sent.

Targeted #2/#3 verification:

- `python -m pytest -q tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py`
- Result: `13 passed in 1.11s`

Frontend/interaction issue verification:

- `python -m pytest -q tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_website_ops_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_settings_ui_copy.py tests/test_skills_ui_copy.py`
- Result: `34 passed in 1.63s`

This strengthens #2/#3 evidence for the AI-native composer: recording can be cancelled, interim/final transcript state is reset, structured text remains editable in the composer, send is blocked while recording/structuring, and brand/expert/model/attachment/skill/voice/send controls remain covered.

## Targeted Follow-Up: Account Identity And Admin Users Evidence

Additional issue-targeted pass for #6 and #7.

Test evidence added:

- `tests/test_account_identity_ui_copy.py`
  - Added authenticated data-binding coverage for TopBar, Sidebar, and SettingsDialog.
  - This verifies that the visible account surfaces read from `useAuth()` and display user name/email, role, account name, missing-account fallback, and identity-unavailable fallback.

Targeted #6/#7 verification:

- `python -m pytest -q tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py`
- Result: `10 passed, 6 warnings in 2.50s`

This strengthens #6 evidence against the issue acceptance criteria: current account identity is visible in stable shell/settings surfaces, uses authenticated user/account data, and has explicit fallback copy for missing or unavailable identity. #7 remains covered by the same run through frontend all-users controls plus backend pagination/search/admin-route tests.

## Targeted Follow-Up: Skill Publish Reference And Management Evidence

Additional issue-targeted pass for #4 against the official issue body.

Current evidence reviewed:

- `tests/test_skills_api.py`
  - Catalog exposes Skill metadata, input/output schemas, status, reference endpoint, and management checks.
  - Detail API exposes prompt/output contract and 404 behavior.
  - Manifest API exposes `opencmo.skill_manifest.v1`, external reference contract, invoke endpoint, auth contract, schemas, and quality checks.
  - Invoke API builds an account-scoped prompt, rejects cross-account projects, rejects inactive accounts, rejects missing brief, and rejects disabled skills.
  - Management API can disable/enable a Skill and propagates status into catalog/detail/manifest/invoke behavior.
- `tests/test_skills_ui_copy.py`
  - Skills page exposes logged-in management entry, account management toggle, localized management labels, project-context invoke preview, and frontend API PATCH contract.
- `tests/test_tool_imports.py`
  - Tool import compatibility remains covered for external/agent-facing reuse paths.

Targeted #4 verification:

- `python -m pytest -q tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_tool_imports.py`
- Result: `16 passed in 2.22s`

This strengthens #4 evidence across the acceptance criteria: OpenCMO has a Skill concept, visible metadata, an external discovery/reference manifest, logged-in management UI/API, and base validation for account context, active state, cross-account access, disabled skills, and invocation payloads.

## Targeted Follow-Up: Website Hosting WeCom And Attribution Chain Evidence

Additional issue-body pass for #1, with the same run also strengthening #8, #10, and #11.

Current evidence reviewed:

- `tests/test_website_ops.py`
  - Website project binding/default project selection.
  - Website post approval preview and direct Website Ops execution.
  - AI/crawler/human audience classification.
  - Verified update run recording content versions only after reviewer success.
  - Failed review does not record content versions or attribution events.
  - Attribution chain includes crawler/AI reference, website visit, and WeCom lead events.
  - Attribution event route records crawler visits, AI references, website visits, and rejects cross-account/invalid event writes.
  - WeCom lead route records source page/channel/session data and rejects cross-account/missing-source writes.
- `tests/test_website_ops_ui_copy.py`
  - Website Ops frontend exposes WeCom lead recorder, attribution event recorder, AI Website Agent naming, visible conversation/evidence copy, image/file attachment context, and history/task surfaces.

Targeted #1/#8/#10/#11 verification:

- `python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py`
- Result: `39 passed in 6.51s`

This strengthens #1 evidence for the requested loop: website binding/update records, AI crawler/reference events, website visits, WeCom lead capture, content-version provenance, attribution-chain summary, and next-step recommendation surfaces. It also keeps #10/#11 guarded against false success by requiring verified update evidence before recording successful content or attribution artifacts.

## Targeted Follow-Up: Voice Workbench CLI And Model Governance Final Audit

Additional issue-body pass for #2, #3, #5, and #9.

Test evidence added:

- `tests/test_ai_workbench_ui_copy.py`
  - Added `test_ai_workbench_voice_status_feedback_covers_required_states`.
  - This verifies user-visible feedback for recording, real-time transcription, structuring, completion, failure, permission denial, unsupported browser, status rendering, and the recording control surface.
- `tests/test_llm_usage.py`
  - Added `test_byok_provider_failure_does_not_affect_other_account_platform_credit_call`.
  - This verifies one account's BYOK provider failure is logged as that account's failed BYOK call and does not prevent another account from succeeding through Platform Credit with separate usage records.

Targeted #2/#3 verification:

- `python -m pytest -q tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py`
- Result: `14 passed in 0.86s`

Targeted #5 verification:

- `python -m pytest -q tests/test_cli_agent.py tests/test_tool_imports.py tests/test_settings_ui_copy.py`
- Result: `15 passed in 1.19s`

Targeted #9 verification:

- `python -m pytest -q tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py`
- Result: `56 passed, 7 warnings in 13.49s`

Issue-body alignment:

- #2: Voice entry, recording/transcription/structuring/done/failure feedback, structured transcript endpoint, fallback cleanup, overlong/empty rejection, structured text returning to composer, and manual send gating are now covered.
- #3: AI Workbench IA, left nav labels, brand-space session ownership, no middle history panel, default task entry, expert hover/selected behavior, composer controls, and real-brand-only dropdown remain covered.
- #5: CLI access exposes agent-friendly JSON capabilities/status/help, structured error contracts, account id/env fallback, inactive-account rejection, plan gating for free trial, paid-only settings copy, and tool import compatibility.
- #9: Settings UI exposes model access and BYOK/Platform Credit modes, settings API gates BYOK by plan and account isolation, usage is tracked by account/mode/provider/status/tokens, failed provider calls are logged, free platform quota is enforced, platform AI model admin routes are gated, and BYOK failure is isolated from another account's platform call.

## Master Issue-Targeted Verification Run

Final issue-targeted suite run after the per-issue follow-ups above.

Command:

`python -m pytest -q tests/test_website_ops.py tests/test_website_ops_ui_copy.py tests/test_chat_voice.py tests/test_ai_workbench_ui_copy.py tests/test_skills_api.py tests/test_skills_ui_copy.py tests/test_cli_agent.py tests/test_tool_imports.py tests/test_llm.py tests/test_llm_usage.py tests/test_ai_models_api.py tests/test_settings_multitenant.py tests/test_settings_ui_copy.py tests/test_account_identity_ui_copy.py tests/test_admin_ui_copy.py tests/test_admin_users.py`

Result:

`143 passed, 7 warnings in 24.02s`

Warnings are existing framework deprecation warnings from Starlette/FastAPI lifecycle APIs and do not indicate failing issue behavior.

## Issue Acceptance Matrix

| Issue | Acceptance coverage | Evidence |
| --- | --- | --- |
| #1 | Website binding/hosting metadata, content update provenance, content versions, crawler/AI reference/website visit/WeCom lead attribution loop, next-step recommendation surfaces, cross-account event rejection | `tests/test_website_ops.py`, `tests/test_website_ops_ui_copy.py`; master run `143 passed` |
| #2 | Voice entry, recording, real-time transcription feedback, structuring, done/failure states, transcript cleanup, no auto-send, manual edit/send, empty/overlong rejection | `tests/test_chat_voice.py`, `tests/test_ai_workbench_ui_copy.py`; master run `143 passed` |
| #3 | AI Workbench navigation/IA, brand session ownership, no middle history panel, default task entry, expert hover/selected states, composer controls, real-brand-only dropdown | `tests/test_ai_workbench_ui_copy.py`; master run `143 passed` |
| #4 | Skill catalog/detail/manifest, external reference contract, invoke contract, account-scoped prompts, disabled-skill behavior, management UI/API, validation | `tests/test_skills_api.py`, `tests/test_skills_ui_copy.py`, `tests/test_tool_imports.py`; master run `143 passed` |
| #5 | Agent-friendly CLI JSON output, capabilities/status/help, structured errors, env account fallback, inactive/free-trial plan gating, paid settings copy | `tests/test_cli_agent.py`, `tests/test_tool_imports.py`, `tests/test_settings_ui_copy.py`; master run `143 passed` |
| #6 | Current account visible in TopBar/Sidebar/Settings, authenticated user/account data binding, role/email/account display, missing/unavailable fallback copy | `tests/test_account_identity_ui_copy.py`; master run `143 passed` |
| #7 | Admin entry from recent users to all users, search, page size, previous/next paging, backend pagination/search/admin authorization/route contract | `tests/test_admin_ui_copy.py`, `tests/test_admin_users.py`; master run `143 passed` |
| #8 | Website Ops user-facing agent name unified as AI Website Agent / OpenCMO Website Ops Expert, internal Hermes naming hidden/normalized | `tests/test_website_ops_ui_copy.py`, `tests/test_website_ops.py`; master run `143 passed` |
| #9 | BYOK/Platform Credit settings, plan-gated BYOK, usage logging by account/mode/provider/status/tokens, failed provider logging, free quota blocking, platform model admin, cross-account isolation | `tests/test_llm.py`, `tests/test_llm_usage.py`, `tests/test_ai_models_api.py`, `tests/test_settings_multitenant.py`, `tests/test_settings_ui_copy.py`; master run `143 passed` |
| #10 | AI-native website continuous conversation, Website Agent composer image/file context, task/history surfaces, real bridge execution/review evidence chain, approval fields | `tests/test_website_ops.py`, `tests/test_website_ops_ui_copy.py`; master run `143 passed` |
| #11 | False-success prevention: bridge success alone is insufficient; failed review marks run failed and records no content/attribution artifacts | `tests/test_website_ops.py`; master run `143 passed` |

## Remaining External State

As of this verification pass, `gh issue list --repo OpenCMO-geo/OpenCMO --state open --limit 20` still reports #1-#11 as OPEN. The server worktree has issue-targeted evidence for the acceptance criteria above, but the GitHub issue state has not yet been changed.

