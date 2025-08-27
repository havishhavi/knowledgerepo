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
