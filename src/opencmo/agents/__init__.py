"""Agent package exports resolved lazily."""

from __future__ import annotations

from importlib import import_module

_EXPORTS = {
    "blog_expert": ("opencmo.agents.blog", "blog_expert"),
    "cmo_agent": ("opencmo.agents.cmo", "cmo_agent"),
    "community_agent": ("opencmo.agents.community", "community_agent"),
    "devto_expert": ("opencmo.agents.devto", "devto_expert"),
    "geo_agent": ("opencmo.agents.geo", "geo_agent"),
    "gitcode_expert": ("opencmo.agents.gitcode", "gitcode_expert"),
    "hackernews_expert": ("opencmo.agents.hackernews", "hackernews_expert"),
    "infoq_expert": ("opencmo.agents.infoq", "infoq_expert"),
    "jike_expert": ("opencmo.agents.jike", "jike_expert"),
    "juejin_expert": ("opencmo.agents.juejin", "juejin_expert"),
    "linkedin_expert": ("opencmo.agents.linkedin", "linkedin_expert"),
    "oschina_expert": ("opencmo.agents.oschina", "oschina_expert"),
    "producthunt_expert": ("opencmo.agents.producthunt", "producthunt_expert"),
    "reddit_expert": ("opencmo.agents.reddit", "reddit_expert"),
    "ruanyifeng_expert": ("opencmo.agents.ruanyifeng", "ruanyifeng_expert"),
    "seo_agent": ("opencmo.agents.seo", "seo_agent"),
    "sspai_expert": ("opencmo.agents.sspai", "sspai_expert"),
    "twitter_expert": ("opencmo.agents.twitter", "twitter_expert"),
    "v2ex_expert": ("opencmo.agents.v2ex", "v2ex_expert"),
    "wechat_expert": ("opencmo.agents.wechat", "wechat_expert"),
    "xiaohongshu_expert": ("opencmo.agents.xiaohongshu", "xiaohongshu_expert"),
    "zhihu_expert": ("opencmo.agents.zhihu", "zhihu_expert"),
}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr = _EXPORTS[name]
    value = getattr(import_module(module_name), attr)
    globals()[name] = value
    return value
