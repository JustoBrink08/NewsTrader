"""Multi-platform discovery sources (social, blogs, news, company PR, web search)."""

from newstrader.sources.collector import collect_all_sources, search_company_news

__all__ = ["collect_all_sources", "search_company_news"]
