# Streamlit UI entrypoint
import streamlit as st

st.set_page_config(page_title="Smart Knowledge Repository", layout="wide")

st.title("Smart Knowledge Repository")


# Tabs: Chat, Browse, Admin
TABS = ["Chat", "Browse", "Admin"]
tab_chat, tab_browse, tab_admin = st.tabs(TABS)

with tab_browse:
	st.header("Browse & Analyze a Profile Link")
	link = st.text_input("Paste a profile or team page URL to analyze:")
	analyze_btn = st.button("Analyze", key="analyze_btn")
	def is_valid_url(url):
		import re
		regex = re.compile(
			r'^(https?://)'  # http:// or https://
			r'([\w.-]+)'    # domain
			r'(:\d+)?'      # optional port
			r'(/[\w./?%&=\-]*)?$', re.IGNORECASE)
		return re.match(regex, url) is not None

	import sys, os
	backend_src = os.path.abspath(os.path.join(os.path.dirname(__file__), "../backend/src"))
	if backend_src not in sys.path:
		sys.path.insert(0, backend_src)
	from services.scraping_service import ProfileScrapingService

	if analyze_btn:
		if not link or not is_valid_url(link):
			st.error("Please enter a valid URL (must start with http:// or https:// and be well-formed).")
		else:
			with st.spinner("Scraping and analyzing..."):
				svc = ProfileScrapingService()
				# Heuristic: if the link looks like a team/listing page, extract all profiles
				if any(x in link.lower() for x in ["team", "leadership", "people", "members", "staff", "group"]):
					profiles = svc.extract_profiles_from_listing(link)
					if profiles:
						st.success(f"Extracted {len(profiles)} profiles from team/listing page!")
						for idx, p in enumerate(profiles, 1):
							with st.expander(f"Profile {idx}: {getattr(p, 'name', '')}"):
								st.json(p.__dict__ if hasattr(p, "__dict__") else p)
					else:
						st.warning("No profiles could be extracted from this team/listing page.")
				else:
					profile = svc.extract_profile(link)
					if profile:
						st.success("Profile extracted!")
						st.json(profile.__dict__ if hasattr(profile, "__dict__") else profile)
					else:
						st.warning("No profile data could be extracted from this link.")
		# ===== Milestone 2: Hybrid Search + Scope Check =====
	st.divider()
	st.subheader("Search the Knowledge Base (Hybrid: FTS + Embeddings)")

	# Point this at your FastAPI
	API_BASE = os.getenv("API_BASE", "http://localhost:8000")  # or replace with a string
	import requests

	with st.form("hybrid_search_form", clear_on_submit=False):
		q = st.text_input("Query", placeholder="e.g., who leads marketing, CTO, head of engineering")
		c1, c2, c3 = st.columns([1,1,1])
		with c1:
			dept = st.text_input("Department (optional)", placeholder="Engineering / Marketing")
		with c2:
			role = st.text_input("Role (optional)", placeholder="CTO / VP Sales")
		with c3:
			k = st.number_input("Top K", min_value=1, max_value=50, value=10, step=1)
		submitted = st.form_submit_button("Search")

	if submitted:
		try:
			# Scope check (badge + suggestions)
			r_scope = requests.get(f"{API_BASE}/scope", params={"query": q}, timeout=20)
			scope = r_scope.json() if r_scope.ok else {"in_scope": True, "reason": "", "suggestions": []}

			# Hybrid search
			r = requests.get(
				f"{API_BASE}/search",
				params={"query": q, "department": dept or None, "role": role or None, "k": k},
				timeout=30,
			)
			data = r.json() if r.ok else {"results": []}

			# Badge + suggestions for OOS
			badge_col, _ = st.columns([1,3])
			if not scope.get("in_scope", True) or not data.get("in_scope", True):
				badge_col.warning("Out of scope")
				if "reason" in scope and scope["reason"]:
					st.write(f"**Reason:** {scope['reason']}")
				sugg = scope.get("suggestions") or data.get("suggestions") or []
				if sugg:
					st.caption("Try:")
					for s in sugg[:3]:
						st.code(s, language="text")
			else:
				badge_col.success("In scope")

			# Results
			results = data.get("results", [])
			if results:
				st.write(f"**{len(results)} result(s):**")
				for i, rres in enumerate(results, 1):
					p = rres["profile"]
					with st.expander(f"{i}. {p.get('name') or 'Unknown'} — {p.get('role') or '—'}  | score: {rres['score']:.3f}"):
						left, right = st.columns([2,1])
						with left:
							st.markdown(f"**Department:** {p.get('department') or '—'}")
							st.markdown(f"**Bio:** {p.get('bio') or '—'}")
							if p.get("source"):
								st.markdown(f"[Source Link]({p['source']})")
							st.json({
								"weights": rres["details"]["w"],
								"z_sem": rres["details"]["z_sem"],
								"z_fts": rres["details"]["z_fts"]
							})
						with right:
							if p.get("photo"):
								st.image(p["photo"], use_container_width=True)
			else:
				st.info("No results.")
		except requests.RequestException as e:
			st.error(f"Search failed: {e}")

	st.divider()
	st.subheader("Admin (Indexing)")
	rc1, rc2 = st.columns([1,3])
	with rc1:
		if st.button("Reindex Embeddings (POST /admin/reindex)"):
			try:
				r = requests.post(f"{API_BASE}/admin/reindex", timeout=120)
				st.success(r.json())
			except requests.RequestException as e:
				st.error(f"Reindex failed: {e}")
	with rc2:
		st.caption("Recomputes embeddings for profiles/snippets and updates the vector index.")
