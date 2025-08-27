import pytest
from backend.src.services.scraping_service import ProfileScrapingService, ProfileIn
from pathlib import Path

@pytest.fixture
def html_fixture(tmp_path):
    html1 = '''<html><body><div class="profile-name">Jane Doe</div><div class="profile-role">CEO</div><div class="profile-bio">Leads the company.</div></body></html>'''
    html2 = '''<html><body><h1>John Smith</h1><h2>Marketing Lead</h2><p class="bio">Drives marketing.</p></body></html>'''
    f1 = tmp_path / "profile1.html"
    f2 = tmp_path / "profile2.html"
    f1.write_text(html1)
    f2.write_text(html2)
    return [str(f1), str(f2)]

def test_extract_profile_html_fixture(monkeypatch, html_fixture):
    svc = ProfileScrapingService()
    # Patch httpx.Client.get to return local HTML
    class DummyResp:
        def __init__(self, text):
            self.text = text
            self.status_code = 200
            self.headers = {"content-type": "text/html"}
    monkeypatch.setattr(svc.session, "get", lambda url: DummyResp(Path(url).read_text()))
    p1 = svc.extract_profile(html_fixture[0])
    p2 = svc.extract_profile(html_fixture[1])
    assert p1.name == "Jane Doe" and p1.role == "CEO"
    assert p2.name == "John Smith" and p2.role == "Marketing Lead"

def test_dedupe(monkeypatch, tmp_path):
    svc = ProfileScrapingService(db_path=str(tmp_path / "test.db"))
    # Patch discovery and extraction
    monkeypatch.setattr(svc, "discover_profiles", lambda url: ["url1", "url2"])
    monkeypatch.setattr(svc, "extract_profile", lambda url: ProfileIn(name="Jane Doe", role="CEO", department=None, bio=None, contact=None, photo=None, source=url))
    monkeypatch.setattr(svc, "extract_related_snippets", lambda url: [])
    result = svc.ingest("seed")
    assert result["added"] == 2
    # Second ingest should skip duplicates
    result2 = svc.ingest("seed")
    assert result2["skipped"] == 2
