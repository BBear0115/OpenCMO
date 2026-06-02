"""UI copy checks for AI Workbench information architecture."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ZH_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "zh.ts"
SIDEBAR = ROOT / "frontend" / "src" / "components" / "layout" / "Sidebar.tsx"
AGENT_GRID = ROOT / "frontend" / "src" / "components" / "chat" / "AgentGrid.tsx"
CHAT_INPUT = ROOT / "frontend" / "src" / "components" / "chat" / "ChatInput.tsx"
CHAT_CONTAINER = ROOT / "frontend" / "src" / "components" / "chat" / "ChatContainer.tsx"
CHAT_PAGE = ROOT / "frontend" / "src" / "pages" / "ChatPage.tsx"
CHAT_HOOK = ROOT / "frontend" / "src" / "hooks" / "useChat.ts"


def test_ai_workbench_nav_and_brand_labels_are_visible():
    source = ZH_LOCALE.read_text()
    sidebar = SIDEBAR.read_text()

    assert '"nav.aiChat": "AI 工作台"' in source
    assert '"nav.agents": "AI 营销专家"' in source
    assert '"nav.websiteOps": "AI 品牌官网"' in source
    assert '"nav.projects": "品牌"' in source
    assert "OPC版" in sidebar


def test_ai_workbench_default_task_entry_copy_matches_issue_three():
    source = ZH_LOCALE.read_text()
    grid = AGENT_GRID.read_text()

    assert '"agentGrid.title": "开始一项 AI 营销任务"' in source
    assert '"agentGrid.subtitle": "可以直接输入任务，CMO 总管会自动分配；也可以先在下方选择一位 AI 营销专家开始。"' in source
    assert '"agentGrid.moreExperts": "查看更多专家"' in source
    assert '"agentGrid.summon": "召唤"' in source
    assert 'FEATURED_AGENT_IDS = ["cmo", "geo", "zhihu", "twitter", "reddit"]' in grid
    for label in ("全渠道营销方案", "竞品深度分析", "提升 AI 可见度", "生成博客文章"):
        assert label in grid


def test_ai_workbench_chat_copy_uses_brand_space_not_project():
    source = ZH_LOCALE.read_text()

    assert '"chat.currentProject": "品牌空间"' in source
    assert '"chat.selectProject": "选择品牌空间"' in source
    assert '"chat.projectContextBadge": "品牌上下文"' in source
    assert '"chat.contextLoaded": "品牌分析就绪"' in source
    assert "针对 {{name}} 项目" not in source



def test_ai_workbench_composer_exposes_required_controls():
    source = CHAT_INPUT.read_text()

    assert 'currentExpertLabel' in source
    assert 't("chat.defaultModel")' in source
    assert 'aria-label={t("chat.attach")}' in source
    assert 't("chat.skillsEntry")' in source
    assert 'brandSpaces.map((project)' in source
    assert 'project.brand_name' in source
    assert 'voiceState === "recording" ? stopVoiceInput : startVoiceInput' in source
    assert '<Send size={16}' in source
    assert 'opencmo_chat_expert' not in source


def test_ai_workbench_brand_space_dropdown_only_uses_real_projects():
    source = CHAT_INPUT.read_text()

    assert 'brandSpaces.map((project)' in source
    assert 'project.brand_name' in source
    assert 'placeholder="搜索' not in source
    assert 'placeholder={t("common.search")}' not in source
    assert 'createProject' not in source
    assert '示例品牌' not in source
    assert 'Example Brand' not in source


def test_ai_workbench_removes_desktop_middle_history_panel():
    source = CHAT_PAGE.read_text()

    assert 'showDesktop={false}' in source
    assert 'brandSessions.map((session)' in source
    assert 'chat.sessions.filter((session) => session.project_id === chat.projectId)' in source


def test_ai_workbench_expert_selection_sets_draft_once_in_workbench():
    source = CHAT_CONTAINER.read_text()

    assert 'const [draftValue, setDraftValue] = useState("")' in source
    assert 'if (expertLabel) onSelectAgent?.(expertLabel)' in source
    assert 'onSelect={selectExpertDraft}' in source
    assert 'draftValue={draftValue}' in source
    assert 'onDraftApplied={clearDraftValue}' in source
    assert 'onSelect={(prompt) => sendMessage(prompt)}' not in source


def test_ai_workbench_expert_cards_hide_summon_until_hover_when_not_selected():
    source = AGENT_GRID.read_text()

    assert 'selected ? (' in source
    assert 'agentGrid.selected' in source
    assert 'opacity-0 shadow-sm ring-1 ring-slate-200 hover:bg-slate-50 group-hover:opacity-100' in source

def test_ai_workbench_reuses_pending_session_creation_for_first_send():
    source = CHAT_HOOK.read_text()

    assert 'useRef<Promise<string> | null>(null)' in source
    assert 'if (creatingSessionRef.current) return creatingSessionRef.current' in source
    assert 'creatingSessionRef.current = pendingSession' in source
    assert 'creatingSessionRef.current = null' in source
    assert 'setInterval' not in source
    assert 'const selectAgent = useCallback((agentName: string) =>' in source


def test_ai_workbench_voice_flow_supports_cancel_and_manual_send_after_structuring():
    source = CHAT_INPUT.read_text()

    assert "const cancelVoiceInput = () =>" in source
    assert "recognitionRef.current?.abort()" in source
    assert "finalTranscriptRef.current = \"\"" in source
    assert "interimTranscriptRef.current = \"\"" in source
    assert 'setVoiceState("idle")' in source
    assert 'setInputValue(result.structured_text || transcript)' in source
    assert 'setVoiceState("done")' in source
    assert 'onSend(value)' in source
    assert 'disabled={disabled || voiceBusy || !value.trim()}' in source
    assert 'if (!value.trim() || disabled || voiceState === "recording" || voiceState === "structuring") return;' in source


def test_ai_workbench_voice_status_feedback_covers_required_states():
    source = CHAT_INPUT.read_text()
    zh = ZH_LOCALE.read_text()

    assert 'setVoiceStatus(t("chat.voiceRecording"))' in source
    assert 'setVoiceStatus(t("chat.voiceTranscribing"))' in source
    assert 'setVoiceStatus(t("chat.voiceStructuring"))' in source
    assert 'setVoiceStatus(result.fallback ? t("chat.voiceDoneFallback") : t("chat.voiceDone"))' in source
    assert 'setVoiceStatus(t("chat.voiceStructureFailed"))' in source
    assert 'setVoiceStatus(t("chat.voiceFailed"))' in source
    assert 'event.error === "not-allowed" ? t("chat.voicePermissionDenied") : t("chat.voiceFailed")' in source
    assert 'setVoiceStatus(t("chat.voiceUnsupported"))' in source
    assert 'voiceStatus && (' in source
    assert 'voiceState === "recording" && (' in source
    for expected in (
        '"chat.voiceRecording": "录音中，可以自然表达。"',
        '"chat.voiceTranscribing": "实时转写中..."',
        '"chat.voiceStructuring": "正在结构化整理..."',
        '"chat.voiceDone": "整理完成，可检查后手动发送。"',
        '"chat.voiceFailed": "语音输入失败，请重试。"',
    ):
        assert expected in zh

