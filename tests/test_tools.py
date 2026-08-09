import agents
import tools

# Test that _call_llm handles different LLM APIs


def test_call_llm_invoke():
    class Dummy:
        def invoke(self, arg):
            return "invoked" + str(arg)

    d = Dummy()
    assert agents._call_llm(d, "x") == "invokedx"


def test_call_llm_run():
    class Dummy:
        def run(self, arg):
            return "run" + str(arg)

    d = Dummy()
    assert agents._call_llm(d, "x") == "runx"


def test_call_llm_callable():
    def func(x):
        return "call" + str(x)

    assert agents._call_llm(func, "x") == "callx"


def test_researcher_uses_multi_source_search(monkeypatch):
    def fake_multi_source_search(query, max_results=5):
        return [{"title": "Test", "url": "http://example.com", "content": "Example", "source_type": "web"}]

    monkeypatch.setattr(agents, "multi_source_search", fake_multi_source_search)
    researcher = agents.create_researcher_agent()
    out = researcher({"input": "test query"})
    assert "output" in out and isinstance(out["output"], str)
    assert out["sources"] == fake_multi_source_search("test query")


def test_multi_source_search_dedupes_by_url(monkeypatch):
    monkeypatch.setattr(tools, "search_serpapi", lambda q, max_results=5: [
        {"title": "A", "url": "http://dup.com", "content": "x", "source_type": "web"}
    ])
    monkeypatch.setattr(tools, "search_arxiv", lambda q, max_results=3: [
        {"title": "A dup", "url": "http://dup.com", "content": "y", "source_type": "arxiv"}
    ])
    monkeypatch.setattr(tools, "search_wikipedia", lambda q, max_results=2: [
        {"title": "B", "url": "http://unique.com", "content": "z", "source_type": "wikipedia"}
    ])

    results = tools.multi_source_search("anything")
    urls = [r["url"] for r in results]
    assert urls.count("http://dup.com") == 1
    assert "http://unique.com" in urls


def test_fact_checker_approves_short_draft():
    fact_checker = agents.create_fact_checker_chain()
    result = fact_checker({"draft": "Too short", "sources": [], "fact_check_number": 0})
    assert result["verdict"] == "APPROVED"


def test_fact_checker_requests_research_when_no_sources():
    fact_checker = agents.create_fact_checker_chain()
    long_draft = "This is a sufficiently long draft. " * 10
    result = fact_checker({"draft": long_draft, "sources": [], "fact_check_number": 0, "main_task": "topic"})
    assert result["verdict"] == "NEEDS_RESEARCH"
    assert result["follow_up_query"] == "topic"
