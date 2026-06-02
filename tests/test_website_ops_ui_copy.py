"""UI copy checks for Website Ops issue acceptance criteria."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEBSITE_OPS_PAGE = ROOT / "frontend" / "src" / "pages" / "WebsiteOpsPage.tsx"


def test_website_ops_agent_tab_uses_ai_native_and_business_agent_name():
    source = WEBSITE_OPS_PAGE.read_text()

    assert 'tabAgent: "AI官网智能体 · OpenCMO 官网运营专家"' in source
    assert 'agentConversation: "AI官网智能体 · OpenCMO 官网运营专家"' in source
    assert 'agentName: "OpenCMO 官网运营专家"' in source
    copy_block = source.split('const websiteOpsCopy =', 1)[1].split('} as const;', 1)[0]
    assert 'Hermes' not in copy_block


def test_website_ops_page_keeps_required_ai_native_labels():
    source = WEBSITE_OPS_PAGE.read_text()

    assert 'title: "AI原生品牌官网"' in source
    assert 'tabOverview: "总览"' in source
    assert 'tabGenerate: "生成运营"' in source
    assert 'tabMonitor: "监控归因"' in source
    assert 'tabRollback: "运维回滚"' in source
    assert 'tabEvolution: "自进化建议"' in source
    assert 'historyTasks: "历史任务"' in source


def test_website_ops_frontend_exposes_wecom_lead_recorder():
    api = (ROOT / "frontend" / "src" / "api" / "websiteOps.ts").read_text()

    assert "WebsiteOpsWeComLeadPayload" in api
    assert "recordWebsiteOpsWeComLead" in api
    assert "/website-ops/wecom-leads" in api


def test_website_ops_voice_button_uses_real_structuring_flow():
    source = WEBSITE_OPS_PAGE.read_text()

    assert 'structureVoiceTranscript' in source
    assert 'window.SpeechRecognition ?? window.webkitSpeechRecognition' in source
    assert 'setOperatorMessage(result.structured_text || transcript)' in source
    assert 'voiceState === "recording" ? stopVoiceInput : startVoiceInput' in source
    assert 'disabled={chatMutation.isPending || voiceBusy || !conversationContextReady || !operatorMessage.trim()}' in source


def test_website_ops_display_normalizes_historical_internal_agent_names():
    source = WEBSITE_OPS_PAGE.read_text()

    assert "function normalizeWebsiteOpsDisplayText" in source
    assert '.replaceAll("Hermes", copy.agentName)' in source
    assert '.replaceAll("AI官网智能体", copy.agentName)' in source
    assert '.replaceAll("AI Website Agent", copy.agentName)' in source
    assert '.replaceAll("OpenCMO Agent", copy.agentName)' in source
    assert 'normalizeWebsiteOpsDisplayText(conversation.title, copy)' in source
    assert 'normalizeWebsiteOpsDisplayText(latestConversation?.summary, copy)' in source



def test_website_ops_frontend_waits_for_conversation_context_before_send():
    source = WEBSITE_OPS_PAGE.read_text()

    assert 'const conversationContextReady = conversationsQuery.isFetched || statusQuery.isFetched;' in source
    assert 'if (!message || chatMutation.isPending || !conversationContextReady) return;' in source
    assert 'disabled={chatMutation.isPending || voiceBusy || !conversationContextReady || !operatorMessage.trim()}' in source
    assert 'sendWebsiteOpsChat(projectId as number, message, locale, activeConversationId)' in source



def test_website_ops_frontend_clears_selected_conversation_when_project_changes():
    source = WEBSITE_OPS_PAGE.read_text()

    assert 'setSelectedConversationId(null);' in source
    assert '}, [projectId]);' in source



def test_website_ops_messages_render_visible_evidence_text():
    source = WEBSITE_OPS_PAGE.read_text()

    assert '<p className="whitespace-pre-wrap break-words leading-6">' in source
    assert 'normalizeWebsiteOpsDisplayText(message.content, copy)' in source


def test_website_ops_image_and_file_upload_enter_chat_context():
    source = WEBSITE_OPS_PAGE.read_text()

    assert "type ChatImageAttachment" in source
    assert "type ChatFileAttachment" in source
    assert "handleChatImageAttachment" in source
    assert "handleChatFileAttachment" in source
    assert "accept=\"image/*\" multiple onChange={handleChatImageAttachment}" in source
    assert "multiple onChange={handleChatFileAttachment}" in source
    assert "attachedImages.map((item)" in source
    assert "attachedFiles.map((item)" in source
    assert "const imageContext = attachedImages.length" in source
    assert "const fileContext = attachedFiles.length" in source
    assert "chatMutation.mutate(message + imageContext + fileContext)" in source
    assert "setAttachedImages([]);" in source
    assert "setAttachedFiles([]);" in source
    assert "attachFile: \"上传附件\"" in source

def test_website_ops_frontend_exposes_general_attribution_event_recorder():
    api = (ROOT / "frontend" / "src" / "api" / "websiteOps.ts").read_text()

    assert "WebsiteOpsAttributionEventType" in api
    assert "WebsiteOpsAttributionEventPayload" in api
    assert "recordWebsiteOpsAttributionEvent" in api
    assert "/website-ops/attribution-events" in api
    for event_type in ("crawler_visit", "ai_reference", "website_visit", "wecom_lead"):
        assert event_type in api

