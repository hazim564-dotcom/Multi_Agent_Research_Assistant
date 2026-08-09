# tools.py
"""Free-tier research tools: SerpAPI (web), arXiv (papers), Wikipedia (encyclopedic).

Replaces the paid Tavily search API. Every result is normalized to the same
shape so the Fact-Checker agent can later verify report claims against the
exact source snippets that were used to write them:

    {"title": str, "url": str, "content": str, "source_type": "web"|"arxiv"|"wikipedia"}
"""

import os
import xml.etree.ElementTree as ET

import requests

SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "")
REQUEST_TIMEOUT = 10


def _safe_get(url: str, params: dict | None = None, headers: dict | None = None):
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp
    except requests.RequestException as exc:
        print(f"[tools] request to {url} failed: {exc}")
        return None


def search_serpapi(query: str, max_results: int = 5) -> list[dict]:
    """Web search via SerpAPI's free tier (100 searches/month, no billing required).

    Silently returns [] if SERPAPI_API_KEY isn't configured, so the rest of
    the free stack (arXiv + Wikipedia) still works without it.
    """
    if not SERPAPI_API_KEY:
        return []

    resp = _safe_get(
        "https://serpapi.com/search",
        params={
            "engine": "google",
            "q": query,
            "num": max_results,
            "api_key": SERPAPI_API_KEY,
        },
    )
    if resp is None:
        return []

    data = resp.json()
    results = []
    for item in data.get("organic_results", [])[:max_results]:
        results.append({
            "title": item.get("title", "Untitled"),
            "url": item.get("link", ""),
            "content": item.get("snippet", ""),
            "source_type": "web",
        })
    return results


def search_arxiv(query: str, max_results: int = 3) -> list[dict]:
    """Academic papers via arXiv's public API (free, no API key)."""
    resp = _safe_get(
        "http://export.arxiv.org/api/query",
        params={
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": max_results,
        },
    )
    if resp is None:
        return []

    results = []
    try:
        root = ET.fromstring(resp.content)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns):
            title = entry.findtext("atom:title", default="Untitled", namespaces=ns).strip()
            summary = entry.findtext("atom:summary", default="", namespaces=ns).strip()
            url = entry.findtext("atom:id", default="", namespaces=ns).strip()
            results.append({
                "title": title,
                "url": url,
                "content": summary,
                "source_type": "arxiv",
            })
    except ET.ParseError as exc:
        print(f"[tools] arXiv response parse error: {exc}")
    return results


def search_wikipedia(query: str, max_results: int = 2) -> list[dict]:
    """Encyclopedic background via Wikipedia's public REST API (free, no API key)."""
    search_resp = _safe_get(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "list": "search",
            "srsearch": query,
            "format": "json",
            "srlimit": max_results,
        },
        headers={"User-Agent": "multi-agent-research-assistant/1.0"},
    )
    if search_resp is None:
        return []

    hits = search_resp.json().get("query", {}).get("search", [])
    results = []
    for hit in hits[:max_results]:
        title = hit.get("title", "Untitled")
        summary_resp = _safe_get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(title)}",
            headers={"User-Agent": "multi-agent-research-assistant/1.0"},
        )
        extract = ""
        page_url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
        if summary_resp is not None:
            summary_data = summary_resp.json()
            extract = summary_data.get("extract", "")
            page_url = summary_data.get("content_urls", {}).get("desktop", {}).get("page", page_url)
        results.append({
            "title": title,
            "url": page_url,
            "content": extract,
            "source_type": "wikipedia",
        })
    return results


def multi_source_search(query: str, max_results: int = 5) -> list[dict]:
    """Fan out a query across SerpAPI + arXiv + Wikipedia and merge the results.

    This is the single entry point the Researcher agent calls. Degrades
    gracefully: if SerpAPI has no key configured, arXiv + Wikipedia alone
    still produce a usable (fully free, no-signup) research pass.
    """
    combined: list[dict] = []
    combined.extend(search_serpapi(query, max_results=max_results))
    combined.extend(search_arxiv(query, max_results=min(3, max_results)))
    combined.extend(search_wikipedia(query, max_results=min(2, max_results)))

    # De-duplicate by URL while preserving order
    seen_urls = set()
    deduped = []
    for item in combined:
        url = item.get("url", "")
        if url and url in seen_urls:
            continue
        seen_urls.add(url)
        deduped.append(item)

    return deduped
