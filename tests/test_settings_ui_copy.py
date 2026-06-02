from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIALOG = ROOT / "frontend" / "src" / "components" / "settings" / "SettingsDialog.tsx"
TYPES = ROOT / "frontend" / "src" / "types" / "index.ts"
ZH_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "zh.ts"
EN_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "en.ts"


def test_settings_model_usage_is_visible_in_model_access_section():
    source = SETTINGS_DIALOG.read_text()
    types = TYPES.read_text()

    assert "model_usage_today: { call_count: number; failed_count: number; total_tokens: number }" in types
    assert "status?.model_usage_today" in source
    assert "settings.modelCallsToday" in source
    assert "settings.modelFailuresToday" in source
    assert "settings.modelTokensToday" in source
    assert "status.model_usage_today.total_tokens" in source


def test_settings_model_usage_copy_is_localized():
    zh = ZH_LOCALE.read_text()
    en = EN_LOCALE.read_text()

    assert "\"settings.modelCallsToday\": \"今日调用\"" in zh
    assert "\"settings.modelTokensToday\": \"Token\"" in zh
    assert "\"settings.modelCallsToday\": \"Calls today\"" in en
    assert "\"settings.modelTokensToday\": \"Tokens\"" in en


def test_settings_exposes_cli_access_for_paid_agent_workflows():
    source = SETTINGS_DIALOG.read_text()
    zh = ZH_LOCALE.read_text()
    en = EN_LOCALE.read_text()

    assert "const cliAllowed = [\"pro\", \"ultra\", \"enterprise\"]" in source
    assert "settings.cliSection" in source
    assert "opencmo agent capabilities --account-id" in source
    assert "opencmo agent status --account-id" in source
    assert "settings.cliPaidOnly" in source
    assert "\"settings.cliSection\": \"CLI 接入\"" in zh
    assert "\"settings.cliSection\": \"CLI access\"" in en

def test_settings_exposes_byok_and_platform_credit_model_modes():
    source = SETTINGS_DIALOG.read_text()
    zh = ZH_LOCALE.read_text()
    en = EN_LOCALE.read_text()

    assert 'useState<"platform_credit" | "byok">("platform_credit")' in source
    assert 'setModelCallMode("platform_credit")' in source
    assert 'setModelCallMode("byok")' in source
    assert 'serverSettings.OPENCMO_MODEL_CALL_MODE = modelCallMode' in source
    assert 'settings.modelModeCredit' in source
    assert 'settings.modelModeByok' in source
    assert 'settings.modelModeByokHint' in source
    assert '"settings.modelModeCredit": "平台 Credit"' in zh
    assert '"settings.modelModeByok": "自带账号"' in zh
    assert '"settings.modelModeCredit": "Platform Credit"' in en
    assert '"settings.modelModeByok": "Bring your own key"' in en

