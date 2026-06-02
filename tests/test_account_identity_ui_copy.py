"""UI copy checks for current account identity visibility."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOP_BAR = ROOT / "frontend" / "src" / "components" / "layout" / "TopBar.tsx"
SIDEBAR = ROOT / "frontend" / "src" / "components" / "layout" / "Sidebar.tsx"
SETTINGS_DIALOG = ROOT / "frontend" / "src" / "components" / "settings" / "SettingsDialog.tsx"
ZH_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "zh.ts"
EN_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "en.ts"


def test_current_account_identity_is_visible_in_shell_surfaces():
    top_bar = TOP_BAR.read_text()
    sidebar = SIDEBAR.read_text()
    settings = SETTINGS_DIALOG.read_text()
    zh = ZH_LOCALE.read_text()
    en = EN_LOCALE.read_text()

    assert '"account.current": "当前账号"' in zh
    assert '"account.account": "账号空间"' in zh
    assert '"account.email": "邮箱"' in zh
    assert '"account.role": "角色"' in zh
    assert '"account.current": "Current account"' in en
    assert '"account.account": "Account"' in en
    assert 't("account.current")' in top_bar
    assert 't("account.email")' in top_bar
    assert 't("account.role")' in top_bar
    assert 't("account.account")' in top_bar
    assert 'account?.name || t("account.accountMissing")' in top_bar
    assert 'account?.name || t("account.accountMissing")' in sidebar
    assert 't("account.current")' in settings


def test_current_account_identity_binds_authenticated_user_and_account_data():
    top_bar = TOP_BAR.read_text()
    sidebar = SIDEBAR.read_text()
    settings = SETTINGS_DIALOG.read_text()

    assert "const { isAuthenticated, user, account, logout } = useAuth();" in top_bar
    assert "isAuthenticated && user" in top_bar
    assert "{user.name || user.email}" in top_bar
    assert "{user.email}" in top_bar
    assert "{user.role}" in top_bar
    assert "{account?.name || t(\"account.accountMissing\")}" in top_bar

    assert "const { isAdmin, user, account } = useAuth();" in sidebar
    assert "user ? (" in sidebar
    assert "{user.name || user.email}" in sidebar
    assert "{user.email}" in sidebar
    assert "{user.role}" in sidebar
    assert "{account?.name || t(\"account.accountMissing\")}" in sidebar
    assert 't("account.identityUnavailable")' in sidebar

    assert "const { user, account } = useAuth();" in settings
    assert "user ? (" in settings
    assert "{user.name || user.email}" in settings
    assert "{user.email}" in settings
    assert "{user.role}" in settings
    assert "{account?.name || t(\"account.accountMissing\")}" in settings
    assert 't("account.identityUnavailable")' in settings

