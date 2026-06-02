from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS_PAGE = ROOT / "frontend" / "src" / "pages" / "SkillsPage.tsx"
ZH_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "zh.ts"
EN_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "en.ts"

def test_skills_page_exposes_management_invocation_preview():
    source = SKILLS_PAGE.read_text()
    assert "invokeSkill(selected.id" in source
    assert "listProjects" in source
    assert "POST " in source and "/invoke" in source
    assert "t(\"skills.invokeTitle\")" in source
    assert "t(\"skills.projectContext\")" in source
    assert "t(\"skills.brief\")" in source
    assert "invokeMutation.mutate()" in source
    assert "InvocationPreview invocation={invocation}" in source
    assert "selected?.management.can_manage && selected?.management.can_reference_external" in source

def test_skills_invocation_copy_is_localized():
    zh = ZH_LOCALE.read_text()
    en = EN_LOCALE.read_text()
    assert "\"skills.invokeTitle\": \"调用预览\"" in zh
    assert "\"skills.invokeTitle\": \"Invoke preview\"" in en

def test_skills_page_exposes_account_management_toggle():
    source = SKILLS_PAGE.read_text()
    zh = ZH_LOCALE.read_text()
    en = EN_LOCALE.read_text()

    assert "updateSkillManagement" in source
    assert "managementMutation.mutate" in source
    assert "selectedEnabled ? t(\"skills.disableManagement\") : t(\"skills.enableManagement\")" in source
    assert "!selected.management.can_manage || managementMutation.isPending" in source
    assert "query.refetch()" in source
    assert "manifestQuery.refetch()" in source
    assert "\"skills.disableManagement\": \"停用管理\"" in zh
    assert "\"skills.enableManagement\": \"启用管理\"" in zh
    assert "\"skills.disableManagement\": \"Disable management\"" in en
    assert "\"skills.enableManagement\": \"Enable management\"" in en


def test_skills_api_exposes_account_management_toggle():
    source = (ROOT / "frontend" / "src" / "api" / "skills.ts").read_text()
    assert "updateSkillManagement" in source
    assert '"/management"' in source
    assert 'method: "PATCH"' in source
    assert "enabled?: boolean" in source

