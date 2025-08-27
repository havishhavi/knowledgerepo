def canonicalize_url(input_url: str, final_url: str = None) -> str:
    """Normalize host to lowercase, strip query/fragments, normalize trailing slash, prefer final_url."""
    url = final_url or input_url
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip('/') + ('/' if parsed.path and not parsed.path.endswith('/') else '')
    canonical = f"{scheme}://{netloc}{path}"
    return canonical

def is_profile_page(html: str, url: str) -> tuple[bool, dict]:
    signals = {}
    score = 0
    url_l = url.lower()
    # Allowlist
    if re.search(r"/(leadership|team|about/leadership)/", url_l):
        score += 2
        signals['allowlist_url'] = True
    # Negative URL
    if re.search(r"/(blog|casestudy|case-study|guide|ebook|post|news)/", url_l):
        score -= 3
        signals['negative_url'] = True
    # Role vocab
    if re.search(r"ceo|cto|cfo|coo|vp|director|founder|partner|lead|principal|chief|head", html, re.I):
        score += 2
        signals['role_vocab'] = True
    # Social/contact
    if re.search(r"mailto:|linkedin.com/in", html, re.I):
        score += 1
        signals['contact'] = True
    # Person microdata
    if re.search(r'(itemtype\s*=\s*"[^"]*Person[^"]*")|(typeof\s*=\s*"Person")', html, re.I):
        score += 1
        signals['microdata'] = True
    is_profile = score >= 3
    signals['score'] = score
    return is_profile, signals
import re
import time
import logging
import httpx
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from collections import deque, defaultdict
import sqlite3

# --- Data Schemas ---
from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass

@dataclass
class ProfileIn:
    name: str
    role: str
    department: Optional[str]
    bio: Optional[str]
    contact: Optional[str]
    photo: Optional[str]
    source: str

@dataclass
class SnippetOut:
    content: str
    profile_id: Optional[int] = None

class ProfileScrapingService:
    def extract_profiles_from_listing(self, seed_url: str) -> list:
        """
        Discover and extract all profiles from a listing or seed URL.
        Returns a list of ProfileIn objects (not persisted).
        """
        discovered = self.discover_profiles(seed_url)
        profiles = []
        for url in discovered:
            profile = self.extract_profile(url)
            if profile and profile.name and profile.role:
                profiles.append(profile)
        return profiles
    def __init__(self, db_path="data/knowledge_repo.db"):
        self.db_path = db_path
        self.session = httpx.Client(timeout=10, follow_redirects=True)
        self.logger = logging.getLogger("ProfileScrapingService")

    def discover_profiles(self, base_url: str, max_depth: int = 2, stay_on_domain: bool = True) -> List[str]:
        """Bounded BFS crawl, prefer allowlist, only keep is_profile=True."""
        discovered = set()
        queue = deque([(base_url, 0)])
        domain = urlparse(base_url).netloc
        visited = set()
        patterns = ["leadership", "team", "about", "people", "staff", "management", "profile", "bio"]
        while queue:
            url, depth = queue.popleft()
            if url in visited or depth > max_depth:
                continue
            visited.add(url)
            try:
                resp = self.session.get(url)
                final_url = resp.url if hasattr(resp, 'url') else url
                canon_url = canonicalize_url(url, str(final_url))
                html = resp.text
                is_profile, signals = is_profile_page(html, canon_url)
                if is_profile:
                    discovered.add(canon_url)
                soup = BeautifulSoup(html, "lxml")
                links = []
                for a in soup.find_all("a", href=True):
                    link = urljoin(url, a["href"])
                    if stay_on_domain and urlparse(link).netloc != domain:
                        continue
                    if link in visited:
                        continue
                    # Prefer allowlist links first
                    if any(p in link.lower() for p in patterns):
                        links.insert(0, link)
                    else:
                        links.append(link)
                for link in links:
                    queue.append((link, depth + 1))
            except Exception as e:
                self.logger.warning(f"Failed to fetch {url}: {e}")
                continue
        return list(discovered)

    def extract_profile(self, url: str) -> Optional[ProfileIn]:
        """Extract profile fields, call is_profile_page, multi-template, contact, photo, LinkedIn, og:image."""
        try:
            resp = self.session.get(url)
            if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
                self.logger.info(f"Skipped non-HTML or failed page: {url}")
                return None
            html = resp.text
            is_profile, signals = is_profile_page(html, url)
            if not is_profile:
                self.logger.info(f"Skipped {url} (not a profile): {signals}")
                return None
            soup = BeautifulSoup(html, "lxml")
            # Multi-template selectors
            name = None
            for sel in ["h1.leader-name", "h1.profile-name", "h1", ".leader-name", ".profile-name", ".name"]:
                el = soup.select_one(sel)
                if el and el.get_text(strip=True):
                    name = el.get_text(strip=True)
                    break
            role = None
            for sel in ["h2.leader-role", "h2.profile-role", "h2", ".leader-role", ".profile-role", ".role"]:
                el = soup.select_one(sel)
                if el and el.get_text(strip=True):
                    role = el.get_text(strip=True)
                    break
            department = None
            for sel in [".leader-department", ".profile-department", ".department"]:
                el = soup.select_one(sel)
                if el and el.get_text(strip=True):
                    department = el.get_text(strip=True)
                    break
            bio = None
            for sel in [".leader-bio", ".profile-bio", ".bio", ".description", "p"]:
                el = soup.select_one(sel)
                if el and el.get_text(strip=True):
                    bio = el.get_text(strip=True)
                    break
            # Contact: mailto, visible emails, LinkedIn
            contact = None
            email = soup.select_one("a[href^='mailto']")
            if email and email.get("href"):
                contact = email.get("href").replace("mailto:", "")
            if not contact:
                m = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", html)
                if m:
                    contact = m.group(0)
            linkedin = soup.find("a", href=re.compile(r"linkedin.com/in"))
            if linkedin and linkedin.get("href"):
                contact = contact + ", " + linkedin.get("href") if contact else linkedin.get("href")
            # Photo: og:image, else nearest img
            photo = None
            og = soup.find("meta", property="og:image")
            if og and og.get("content"):
                photo = og.get("content")
            if not photo:
                for sel in [".profile-photo img", ".leader-photo img", "img.profile", "img.leader", "img"]:
                    el = soup.select_one(sel)
                    if el and el.get("src"):
                        photo = urljoin(url, el.get("src"))
                        break
            # Normalize and canonicalize
            def norm(x):
                return re.sub(r'\s+', ' ', x).strip() if x else None
            canonical_source = canonicalize_url(url, str(resp.url) if hasattr(resp, 'url') else None)
            if not name or not role:
                self.logger.info(f"No profile extracted from {url} (name or role missing)")
                return None
            self.logger.info(f"Extracted profile: {name} ({role}) from {url}")
            return ProfileIn(
                name=norm(name),
                role=norm(role),
                department=norm(department),
                bio=norm(bio),
                contact=norm(contact),
                photo=photo,
                source=canonical_source
            )
        except Exception as e:
            self.logger.warning(f"Failed to extract profile from {url}: {e}")
            return None

    def extract_related_snippets(self, url: str) -> List[SnippetOut]:
        """Extract related snippets (bullets, facts, headings) from a profile page."""
        try:
            resp = self.session.get(url)
            if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
                return []
            soup = BeautifulSoup(resp.text, "lxml")
            snippets = []
            for li in soup.select("li"):  # bullet points
                txt = li.get_text(strip=True)
                if txt:
                    snippets.append(SnippetOut(content=txt))
            for h in soup.select("h2, h3, h4"):
                txt = h.get_text(strip=True)
                if txt:
                    snippets.append(SnippetOut(content=txt))
            return snippets
        except Exception:
            return []

    def ingest(self, seed_url: str) -> Dict:
        """Ingest profiles and snippets from a seed URL into SQLite, upsert/dedupe by canonical source."""
        conn = sqlite3.connect(self.db_path)
        from backend.src.search.indexing import ensure_fts
        ensure_fts(conn)
        discovered = self.discover_profiles(seed_url)
        added, updated, skipped_dupe = 0, 0, 0
        for url in discovered:
            profile = self.extract_profile(url)
            if not profile or not profile.name or not profile.role:
                continue
            # Upsert by canonical source
            row = conn.execute("SELECT name, role, department, bio, contact, photo FROM profiles WHERE source=?", (profile.source,)).fetchone()
            if row:
                # If nothing changes, skip
                if (profile.name, profile.role, profile.department, profile.bio, profile.contact, profile.photo) == row:
                    skipped_dupe += 1
                    continue
                conn.execute("UPDATE profiles SET name=?, role=?, department=?, bio=?, contact=?, photo=? WHERE source=?",
                    (profile.name, profile.role, profile.department, profile.bio, profile.contact, profile.photo, profile.source))
                updated += 1
                profile_id = conn.execute("SELECT id FROM profiles WHERE source=?", (profile.source,)).fetchone()[0]
            else:
                cur = conn.execute("INSERT INTO profiles (name, role, department, bio, contact, photo, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (profile.name, profile.role, profile.department, profile.bio, profile.contact, profile.photo, profile.source))
                profile_id = cur.lastrowid
                added += 1
            for snippet in self.extract_related_snippets(url):
                conn.execute("INSERT INTO snippets (profile_id, content) VALUES (?, ?)", (profile_id, snippet.content))
        conn.commit()
        ensure_fts(conn)
        self.logger.info(f"Ingest complete: added={added}, updated={updated}, skipped_dupe={skipped_dupe}, discovered={len(discovered)}")
        print(f"Profiles added: {added}, updated: {updated}, skipped_dupe: {skipped_dupe}, discovered: {len(discovered)}")
        return {"added": added, "updated": updated, "skipped_dupe": skipped_dupe, "discovered": len(discovered)}

# CLI entry point
if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", required=True, help="Seed URL for profile discovery")
    args = parser.parse_args()
    svc = ProfileScrapingService()
    result = svc.ingest(args.seed)
    print(f"Profiles added: {result['added']}, skipped: {result['skipped']}, discovered: {result['discovered']}")
