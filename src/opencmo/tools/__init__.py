"""Tool package exports.

Tools depend on optional provider SDKs, so exports are resolved lazily. This
keeps unrelated web routes importable when a specific tool dependency is not
installed in a lightweight runtime or test environment.
"""

from __future__ import annotations

from importlib import import_module

_EXPORTS = {
    "crawl_website": ("opencmo.tools.crawl", "crawl_website"),
    "web_search": ("opencmo.tools.search", "web_search"),
    "audit_page_seo": ("opencmo.tools.seo_audit", "audit_page_seo"),
    "analyze_competitor": ("opencmo.tools.competitor", "analyze_competitor"),
    "scan_geo_visibility": ("opencmo.tools.geo", "scan_geo_visibility"),
    "scan_community": ("opencmo.tools.community", "scan_community"),
    "fetch_discussion_detail": ("opencmo.tools.community", "fetch_discussion_detail"),
    "analyze_community_patterns": ("opencmo.tools.community", "analyze_community_patterns"),
    "get_seo_trends": ("opencmo.tools.trends", "get_seo_trends"),
    "get_geo_trends": ("opencmo.tools.trends", "get_geo_trends"),
    "check_keyword_ranking": ("opencmo.tools.serp_tracker", "check_keyword_ranking"),
    "get_serp_trends": ("opencmo.tools.serp_tracker", "get_serp_trends"),
    "research_blog_topic": ("opencmo.tools.blog_writer", "research_blog_topic"),
    "send_email_report": ("opencmo.tools.email_report", "send_email_report"),
    "publish_to_reddit": ("opencmo.tools.publishers", "publish_to_reddit"),
    "publish_to_twitter": ("opencmo.tools.publishers", "publish_to_twitter"),
    "research_trend": ("opencmo.tools.trend_research", "research_trend"),
}

_MODULES = {
    "email_report": "opencmo.tools.email_report",
    "publishers": "opencmo.tools.publishers",
    "performance_tracker": "opencmo.tools.performance_tracker",
}

__all__ = list(_EXPORTS) + list(_MODULES)


def __getattr__(name: str):
    if name in _MODULES:
        value = import_module(_MODULES[name])
        globals()[name] = value
        return value
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr = _EXPORTS[name]
    value = getattr(import_module(module_name), attr)
    globals()[name] = value
    return value
