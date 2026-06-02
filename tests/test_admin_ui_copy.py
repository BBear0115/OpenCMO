"""UI copy checks for Admin user management."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADMIN_PAGE = ROOT / "frontend" / "src" / "pages" / "AdminPage.tsx"
ZH_LOCALE = ROOT / "frontend" / "src" / "i18n" / "locales" / "zh.ts"


def test_admin_user_management_copy_covers_all_users_flow():
    page = ADMIN_PAGE.read_text()
    zh = ZH_LOCALE.read_text()

    assert '"trial.viewAllUsers": "查看全部用户"' in zh
    assert '"trial.allUsers": "全部用户"' in zh
    assert '"trial.backToRecentUsers": "返回最近用户"' in zh
    assert '"trial.searchUsersPlaceholder"' in zh
    assert '"trial.previousPage": "上一页"' in zh
    assert '"trial.nextPage": "下一页"' in zh
    assert 'setShowAllUsers(true)' in page
    assert 'setShowAllUsers(false)' in page
    assert 'getAdminUsers({ page: userPage, page_size: userPageSize, q: userSearch })' in page



def test_admin_all_users_view_exposes_pagination_and_search_controls():
    page = ADMIN_PAGE.read_text()
    zh = ZH_LOCALE.read_text()

    assert 'queryKey: ["admin-users", userPage, userPageSize, userSearch]' in page
    assert 'enabled: showAllUsers' in page
    assert 'onChange={(event) => { setUserSearch(event.target.value); setUserPage(1); }}' in page
    assert '[20, 50, 100].map((size)' in page
    assert 'disabled={!allUsers.data || userPage <= 1}' in page
    assert 'disabled={!allUsers.data || userPage >= allUsers.data.total_pages}' in page
    assert 't("trial.pageOf", { page: allUsers.data.page, pages: allUsers.data.total_pages })' in page
    assert '"trial.searchUsers": "按邮箱或用户名搜索"' in zh
    assert '"trial.pageSize": "每页用户数"' in zh
