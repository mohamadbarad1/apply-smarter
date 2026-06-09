#!/usr/bin/env python3
"""
analyze_job.py -- Uses Claude API to analyze a job posting and produce config.json

Input:  JOB_INPUT environment variable (URL or raw text description)
Output: config.json with all fields needed by apply_linux.py

Usage (locally):
    JOB_INPUT="https://..." python analyze_job.py
    JOB_INPUT="Senior Data Scientist at ..." python analyze_job.py
"""

import os
import sys
import json
import re
import time
import anthropic


# ── Personalise this (two lines to change) ────────────────────────────────────
# Must match the name in your profile.md header.
CANDIDATE_FIRST_NAME = "YourFirstName"
CANDIDATE_FULL_NAME  = "Your Full Name"


# -- Anti-AI writing directive ------------------------------------------------

WRITING_STYLE_DIRECTIVE = """
WRITING STYLE -- MANDATORY RULES (apply to every word of output text):

BANNED VOCABULARY -- never use any of these words or phrases:
delve, tapestry, landscape (figurative), testament, vibrant, pivotal, crucial,
intricate, meticulous, bolster, garner, underscore, interplay, multifaceted,
nuanced (as filler), foster, leverage (as verb), utilize (use "use"), commence
(use "start"), facilitate, encompass, paramount, groundbreaking, cutting-edge,
game-changing, transformative, revolutionize, seamless, robust (outside
engineering), comprehensive, endeavor, aforementioned, harnessing, spearheading,
navigating (figurative), showcasing, highlighting, emphasizing, enhancing,
unprecedented, remarkable, stunning, profound, in essence, synergy, pain points,
moving forward, rest assured, it goes without saying, empower, elevate, streamline,
supercharge, bridge the gap, move the needle

BANNED PHRASES -- never use any of these:
"In today's [adj] [noun]", "It's worth noting that", "It's important to note that",
"At its core", "In the realm of", "When it comes to", "A testament to",
"Not just X, but Y", "This is where X comes in", "At the end of the day",
"The bottom line is", "In a nutshell", "Unlock the power of",
"In conclusion", "Overall," (as paragraph opener), "Firstly... Secondly... Thirdly...",
"Moreover,", "Furthermore,", "Additionally,", "Interestingly,", "Notably,",
"Importantly,", "Indeed,"

BANNED COVER LETTER OPENERS -- the first sentence of a cover letter must NEVER:
- Claim the role is a perfect or precise match
- Open with enthusiasm about the company without evidence
- Use "passion", "dream role", "perfect opportunity", "perfect fit" as the hook
- Make a generic fit-proclamation of any kind

CORRECT COVER LETTER OPENING -- the first sentence must:
- State a specific, concrete capability or achievement that directly answers
  the primary requirement of the role
- Lead with WHAT YOU BRING, not how well you fit
- Be factual and evidenced, not aspirational

POTENTIALKÆDEN -- 4-STEP CHAIN (mandatory for every claim):
Move every statement at least to Step 2 (Adfærd). Never stay at Step 1 (Egenskab).

Step 1 -- Egenskab (FORBIDDEN as standalone claim):
  Strategisk, Resultatorienteret, Struktureret, Stærk kommunikator, Ansvarsbevidst,
  Relationel, Løsningsorienteret, Dedikeret, Engageret, Selvstændig, Nysgerrig,
  Strategic, Analytical, Results-oriented, Strong communicator, Detail-oriented.
  Never write these as standalone claims. Write what lies UNDERNEATH them.

Step 2 -- Adfærd (minimum required for every claim):
  Describe the concrete behaviour the trait produces, tied to a specific type of task.

Step 3 -- Effekt (preferred for every key claim):
  Add what the behaviour produced for others -- what became better, faster, clearer.

Step 4 -- Mønster (for the profile opening):
  The opening sentence of NEW_PROFILE must show the recurring thread across multiple
  roles -- not a single event, but the pattern that holds across the CV.

STRONG VERBS -- start every key claim with one:
  DA: Omsatte, Skabte, Løftede, Reducerede, Samlede, Forhandlede, Byggede, Vendte,
      Frigjorde, Prioriterede, Etablerede, Definerede, Strukturerede, Drev
  EN: Built, Translated, Delivered, Reduced, Led, Structured, Drove, Established,
      Accelerated, Secured, Designed, Converted, Consolidated, Freed up

WEAK VERBS -- never use to describe impact:
  DA: "Ansvarlig for", "Deltog i", "Var med til", "Arbejdede med", "Bidrog til",
      "Havde fokus på", "Involveret i", "Medvirkede ved", "Understøttede"
  EN: "Responsible for", "Participated in", "Assisted with", "Worked on",
      "Contributed to", "Involved in", "Supported", "Helped with"

POTENTIALKÆDEN 3-QUESTION CHECK (apply mentally before writing each sentence):
  1. Does it show BEHAVIOUR (not just a trait)?
  2. Does it show EFFECT (what changed for others)?
  3. Can the same behaviour be traced across 2+ roles (making it a PATTERN)?

STRUCTURAL RULES:
- No rule of three: don't default to listing exactly three things. Use two, four, or one.
- Vary sentence length: never write three consecutive sentences of the same length.
  Mix short punchy sentences with longer ones that develop a thought.
- No parataxis: don't chain short declarative sentences. Connect related thoughts with
  conjunctions, semicolons, or subordinate clauses.
- No passive voice: write active and direct.
- No corporate pep talk: specific and technical, not cheerleading generalities.
- Be specific: name actual tools, methods, numbers where possible.
- Use contractions: don't/can't/it's/I'm -- not do not/cannot/it is/I am.

COVER LETTER STRUCTURE (4 paragraphs max):
P1 -- CAPABILITY HOOK: One or two sentences. Open with a specific capability or
     concrete experience that directly addresses the role's primary requirement.
     No match-proclamation. Evidence first, enthusiasm second.
P2 -- EXPERIENCE MAPPING: Connect 2-3 concrete experiences to the stated job
     requirements. Name the tool, method, or context. Action → result framing.
     Do not list everything; pick what is most relevant to THIS role.
P3 -- DOMAIN RELEVANCE: Show you understand the organisation's specific challenge
     or mission, and explain concretely why your background equips you to contribute.
     One short reference to the organisation's actual work (named, not generic).
P4 -- CLOSE: One short sentence. Forward-looking and specific. No "I look forward
     to hearing from you" boilerplate. Name what you want to contribute, not just
     that you want to be considered.

PUNCTUATION:
- Em dashes: maximum ONE per 500 words. Replace extras with semicolons or colons.
- No exclamation marks.
- Semicolons are encouraged; they read as human.
"""


# -- Candidate profile --------------------------------------------------------

_FALLBACK_CANDIDATE_CONTEXT = """
[Fallback profile — replace profile.md with your own content.]
Professional with relevant experience. Seeking new opportunities.
"""


def _load_profile() -> str:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    profile_path = os.path.join(script_dir, "profile.md")
    if not os.path.exists(profile_path):
        print("  WARNING: profile.md not found -- using built-in fallback context.")
        return _FALLBACK_CANDIDATE_CONTEXT
    size = os.path.getsize(profile_path)
    if size < 1500:
        print(f"  WARNING: profile.md is only {size} bytes -- may be incomplete.")
    with open(profile_path, encoding="utf-8") as f:
        return f.read()


# -- Domain detection ---------------------------------------------------------
# Customise these keyword lists to match your target job domains.

_DOMAIN_KEYWORDS = {
    "data_science": [
        "data scientist", "data science", "machine learning", "deep learning",
        "ml engineer", "ai engineer", "neural network", "python", "r programming",
        "scikit-learn", "pytorch", "tensorflow", "nlp", "computer vision",
        "model deployment", "mlops", "feature engineering", "statistical modelling",
        "predictive model",
    ],
    "software_engineering": [
        "software engineer", "backend", "frontend", "full stack", "devops",
        "kubernetes", "docker", "ci/cd", "api", "microservices", "cloud",
        "aws", "azure", "gcp", "typescript", "javascript", "java", "golang",
    ],
    "product": [
        "product manager", "product owner", "roadmap", "user research",
        "agile", "scrum", "okr", "stakeholder", "discovery", "delivery",
    ],
    "analytics": [
        "analyst", "business intelligence", "bi", "tableau", "power bi",
        "looker", "dbt", "sql", "data warehouse", "etl", "reporting",
        "kpi", "dashboard",
    ],
    "research": [
        "research", "phd", "academia", "publication", "clinical trial",
        "study design", "statistics", "r programming", "stata", "spss",
        "systematic review", "meta-analysis",
    ],
}


def detect_domains(text: str) -> list:
    """
    Weighted domain detection.
    Primary domain = domain with most keyword hits (minimum 2).
    Secondary domains included only if they have >= 3 hits.
    """
    text_lower = text.lower()
    hit_counts = {}
    for domain, keywords in _DOMAIN_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in text_lower)
        if hits >= 2:
            hit_counts[domain] = hits

    if not hit_counts:
        return ["general"]

    sorted_domains = sorted(hit_counts.items(), key=lambda x: x[1], reverse=True)
    primary = sorted_domains[0][0]
    detected = [primary]
    for domain, hits in sorted_domains[1:]:
        if hits >= 3:
            detected.append(domain)
    return detected


def _domain_emphasis_block(domains: list) -> str:
    """
    Returns extra context for Claude about what to emphasise given detected domains.
    Customise these blocks to highlight your strongest experiences per domain.
    """
    if "general" in domains:
        return (
            "DOMAIN CONTEXT: General role detected. "
            "Draw on the candidate's broadest and most transferable strengths from their profile."
        )
    parts = []
    # Add domain-specific emphasis blocks here based on your profile.
    # Example:
    # if "data_science" in domains:
    #     parts.append(
    #         "DATA SCIENCE ROLE -- emphasise:\n"
    #         "- [Your key data science experience]\n"
    #         "- [Your strongest tools/methods]\n"
    #     )
    if not parts:
        return f"DOMAIN CONTEXT: {', '.join(domains)} role. Prioritise the most relevant experiences from the candidate profile."
    return "\n\n".join(parts)


# -- URL fetching -------------------------------------------------------------

MIN_CONTENT_LENGTH = 300

_AUTHWALL_SIGNALS = [
    "join linkedin", "sign up | linkedin", "agree & join linkedin",
    "log in to apply", "sign in to apply", "please log in",
    "create account to apply", "you must be logged in",
    "login to view", "sign in to view",
]

def _is_authwall(text: str) -> bool:
    lower = text.lower()
    hits = sum(1 for s in _AUTHWALL_SIGNALS if s in lower)
    return hits >= 2

def _is_linkedin_url(url: str) -> bool:
    return "linkedin.com" in url.lower()


def fetch_via_jina(url: str) -> str:
    import requests
    jina_url = f"https://r.jina.ai/{url}"
    headers = {
        "Accept": "text/plain",
        "User-Agent": "Mozilla/5.0",
        "X-Return-Format": "text",
        "X-Remove-Selector": "header,nav,footer,aside",
    }
    print("  Fetching via Jina AI Reader...")
    for attempt in range(1, 3):
        try:
            resp = requests.get(jina_url, headers=headers, timeout=30)
            resp.raise_for_status()
            text = resp.text.strip()
            text = re.sub(r"\n{3,}", "\n\n", text)
            return text[:16000]
        except Exception as exc:
            if attempt < 2:
                print(f"  Jina attempt {attempt} failed ({exc}) -- retrying in 3s...")
                time.sleep(3)
            else:
                raise


def fetch_direct(url: str) -> str:
    import requests
    from bs4 import BeautifulSoup
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:16000]


def fetch_url(url: str) -> str:
    if _is_linkedin_url(url):
        print("\n" + "!" * 60)
        print("  LinkedIn URLs require authentication and cannot be fetched.")
        print("  ACTION NEEDED:")
        print("    1. Open the job on LinkedIn in your browser")
        print("    2. Copy the full job description text")
        print("    3. Paste the text into the workflow instead of the URL")
        print("!" * 60 + "\n")
        sys.exit(1)

    try:
        text = fetch_via_jina(url)
        if len(text) >= MIN_CONTENT_LENGTH:
            if _is_authwall(text):
                print("\n" + "!" * 60)
                print("  URL returned a login/authentication page, not a job posting.")
                print("  ACTION NEEDED: paste the job description text directly.")
                print("!" * 60 + "\n")
                sys.exit(1)
            print(f"  Jina Reader: {len(text):,} chars extracted.")
            return text
        print("  Jina returned too little content -- trying direct fetch...")
    except Exception as exc:
        print(f"  Jina Reader failed ({exc}) -- trying direct fetch...")
    try:
        text = fetch_direct(url)
        if len(text) >= MIN_CONTENT_LENGTH:
            if _is_authwall(text):
                print("\n" + "!" * 60)
                print("  URL returned a login/authentication page, not a job posting.")
                print("  ACTION NEEDED: paste the job description text directly.")
                print("!" * 60 + "\n")
                sys.exit(1)
            print(f"  Direct fetch: {len(text):,} chars extracted.")
            return text
    except Exception as exc:
        print(f"  Direct fetch also failed: {exc}")
    print("\n" + "!" * 60)
    print("  Could not extract content from the URL.")
    print("  Try pasting the full job description text directly.")
    print("!" * 60 + "\n")
    sys.exit(1)


# -- Multi-role pre-analysis --------------------------------------------------

def pre_analyze_roles(job_text: str, candidate_profile: str,
                      client: anthropic.Anthropic) -> dict:
    prompt = f"""You are a senior recruiter performing JD intelligence extraction.
Decode this job posting into structured hiring intelligence, then score the candidate.

CANDIDATE PROFILE:
{candidate_profile[:3000]}

JOB POSTING:
{job_text}

Tasks:

1. ROLES: List all distinct roles advertised. Score each for candidate fit (1-10).
   Select the single best-fit role.

2. ATS KEYWORDS: Extract 8-12 specific terms/phrases a recruiter or ATS would scan for.
   These are words that must appear naturally in the CV profile and cover letter.
   Include: job title variants, required tools/methods, domain terms, key responsibilities.

3. PRIMARY REQUIREMENTS: List the 4-5 hard requirements for the role.

4. SUCCESS SIGNALS: What does great performance look like in this role?

5. CANDIDATE ALIGNMENT:
   - Strengths: where the candidate profile directly maps to requirements
   - Gaps: honest gaps where the candidate has weak or no evidence

Return ONLY this JSON (no markdown, no explanation):
{{
  "roles_found": [
    {{"title": "<exact role title>", "fit_score": <1-10>, "fit_reason": "<one sentence>"}}
  ],
  "selected_role": "<title of best-fit role>",
  "selection_reason": "<one sentence>",
  "ats_keywords": ["<term1>", "<term2>", ...],
  "primary_requirements": ["<req1>", "<req2>", ...],
  "success_signals": ["<signal1>", "<signal2>", ...],
  "candidate_strengths": ["<strength1>", "<strength2>", ...],
  "candidate_gaps": ["<gap1>", "<gap2>", ...]
}}"""

    msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    resp = msg.content[0].text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", resp)
    if m:
        resp = m.group(1).strip()
    try:
        return json.loads(resp)
    except json.JSONDecodeError:
        print("  WARNING: role pre-analysis returned unparseable JSON -- continuing without it.")
        return {
            "roles_found": [], "selected_role": "", "selection_reason": "pre-analysis failed",
            "ats_keywords": [], "primary_requirements": [],
            "success_signals": [], "candidate_strengths": [], "candidate_gaps": [],
        }


# -- Claude API analysis ------------------------------------------------------

def analyze_with_claude(job_text: str, role_preference: str = "",
                        candidate_profile: str = "",
                        detected_domains: list = None,
                        failure_context: str = "",
                        jd_intelligence: dict = None) -> dict:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not set.")
        sys.exit(1)
    client = anthropic.Anthropic(api_key=api_key)
    if not candidate_profile:
        candidate_profile = _FALLBACK_CANDIDATE_CONTEXT

    role_pref_block = ""
    if role_preference:
        role_pref_block = f"\nROLE TO APPLY FOR (already selected): {role_preference}\n"

    domain_emphasis = _domain_emphasis_block(detected_domains or ["general"])
    domains_str = ", ".join(detected_domains or ["general"])

    jd_intel_block = ""
    if jd_intelligence:
        ats_kws   = jd_intelligence.get("ats_keywords", [])
        reqs      = jd_intelligence.get("primary_requirements", [])
        signals   = jd_intelligence.get("success_signals", [])
        strengths = jd_intelligence.get("candidate_strengths", [])
        gaps      = jd_intelligence.get("candidate_gaps", [])
        jd_intel_block = f"""
JD INTELLIGENCE (extracted from this posting -- use to drive content):

ATS KEYWORDS -- weave ALL of these naturally into NEW_PROFILE and COVER_LETTER:
{chr(10).join(f"  - {k}" for k in ats_kws)}

PRIMARY REQUIREMENTS -- address each of these explicitly:
{chr(10).join(f"  - {r}" for r in reqs)}

SUCCESS SIGNALS -- what great performance looks like in this role:
{chr(10).join(f"  - {s}" for s in signals)}

CANDIDATE STRENGTHS (map these prominently):
{chr(10).join(f"  - {s}" for s in strengths)}

CANDIDATE GAPS (handle carefully -- omit or frame as learning readiness):
{chr(10).join(f"  - {g}" for g in gaps)}

CONTENT RULES DERIVED FROM INTELLIGENCE:
- NEW_PROFILE: Sentence 2 or 3 must directly address the top primary requirement.
- COVER_LETTER P2: Name at least 2 ATS keywords in context (not as a list).
- COVER_LETTER P3: Reference one success signal and show evidence for it.
- Gaps: omit entirely, OR "my background in [related area] means I can develop
  quickly in [gap area]" -- nothing stronger than that.
"""

    retry_block = ""
    if failure_context:
        retry_block = f"""
RETRY NOTICE -- previous generation attempt failed these quality checks:
{failure_context}
Fix ALL of these issues in this new attempt. Do not repeat the same mistakes.
"""

    prompt = f"""You are helping {CANDIDATE_FULL_NAME} prepare a tailored job application.
They are the one sending the application -- write all text in FIRST PERSON (I/jeg).

CANDIDATE PROFILE (do not reproduce verbatim -- use as context):
{candidate_profile}

DETECTED JOB DOMAINS: {domains_str}
TAILORING EMPHASIS:
{domain_emphasis}
{jd_intel_block}{role_pref_block}{retry_block}
JOB POSTING:
{job_text}

{WRITING_STYLE_DIRECTIVE}

Return a single valid JSON object with these exact fields:

{{
  "ROLE": "<Exact title of the role being applied for -- as stated in the posting.>",
  "COMPANY": "<Exact company/organisation name.>",
  "LANG": "<EN or DA -- match the primary language of the posting.>",
  "PHOTO": <true or false -- Default TRUE. Set to false ONLY if the posting explicitly says to omit a photo.>,
  "COVER_LETTER_REQUIRED": <true or false -- see detection rules below>,
  "NEW_PROFILE": "<EXACTLY 4 sentences in FIRST PERSON -- no more, no fewer. Sentence 1: short and punchy (8-12 words). Sentence 2: longer (20-30 words) -- most relevant technical experience. Sentence 3: medium (15-20 words) -- directly relevant to THIS role. Sentence 4: short (8-14 words). Clearly varied sentence lengths. Do NOT open with I or Jeg. Active voice. No banned vocabulary.>",
  "COVER_LETTER": "<Full cover letter body in FIRST PERSON and LANG. 3-4 paragraphs. No salutation. No sign-off. Company name must appear. OPENING RULE: first sentence must open with a specific, concrete capability -- NEVER a match-proclamation. null if not required.>",
  "CITATION_QUOTE": "<Real, verifiable quote max 20 words. Relevant to role/domain. Same language as LANG.>",
  "CITATION_AUTHOR": "<-- Firstname Lastname (real person, verifiable).>"
}}

COVER LETTER DETECTION RULES:
Set COVER_LETTER_REQUIRED = true if the posting contains BOTH of these together:
  DA: "ansøgning" AND "cv" appear anywhere in the posting text
  EN: "application" AND "cv" appear anywhere in the posting text
Also set true for: cover letter, covering letter, ansøgningsbrev, motivationsbrev.
Set false ONLY if posting mentions only CV or explicitly says no cover letter.

FIRST PERSON RULES:
- Every sentence must use I/jeg, my/mine/mit, I have/jeg har etc.
- Never refer to the applicant in third person.
- Opening sentence: must NOT start with bare "I" or "Jeg".

ACCURACY RULES (non-negotiable):
- Every factual claim must be directly evidenced in the CANDIDATE PROFILE above.
- Do not extrapolate, combine, or invent experience.
- Skill gaps: omit, or write "my background in [related area] means I can develop
  quickly in [gap area]" -- nothing stronger than that.

Return ONLY the raw JSON object. No markdown fences."""

    print("  Calling Claude API (sonnet)...")
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    response_text = message.content[0].text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", response_text)
    if m:
        response_text = m.group(1).strip()
    try:
        return json.loads(response_text)
    except json.JSONDecodeError as exc:
        print(f"ERROR: Claude returned invalid JSON.\nRaw response:\n{response_text}")
        raise exc


# -- Post-generation quality pass ---------------------------------------------

def fix_language_and_cover_letter(client: anthropic.Anthropic, config: dict) -> dict:
    lang = config.get("LANG", "EN")
    cl_required = config.get("COVER_LETTER_REQUIRED", False)
    cover_letter = config.get("COVER_LETTER")

    if cl_required and not cover_letter:
        print("  WARNING: Cover letter required but missing -- generating now...")
        role_v = config.get("ROLE", "")
        company_v = config.get("COMPANY", "")
        lang_label = "Danish (DA)" if lang == "DA" else "English (EN)"
        da_rule = "Every word must be natural, standard Danish." if lang == "DA" else ""
        cl_prompt = (
            f"Write a cover letter body in FIRST PERSON for a job application.\n"
            f"Role: {role_v} at {company_v}.\n\n"
            f"CANDIDATE BACKGROUND:\n{_FALLBACK_CANDIDATE_CONTEXT}\n\n"
            f"{WRITING_STYLE_DIRECTIVE}\n\n"
            f"Rules:\n"
            f"- Language: {lang_label}\n"
            f"- Written entirely in first person -- never third person\n"
            f"- 3-5 paragraphs, no salutation, no sign-off\n"
            f"- Company name ({company_v}) must appear in the letter\n"
            f"- {da_rule}\n"
            f"Return ONLY the plain text cover letter body."
        )
        msg = client.messages.create(
            model="claude-sonnet-4-6", max_tokens=2048,
            messages=[{"role": "user", "content": cl_prompt}],
        )
        config["COVER_LETTER"] = msg.content[0].text.strip()
        print("  Cover letter generated.")

    profile = config.get("NEW_PROFILE", "")
    cover = config.get("COVER_LETTER", "") or ""
    style_prompt = (
        f"Editor enforcing anti-AI writing style. Fix all violations below.\n\n"
        f"{WRITING_STYLE_DIRECTIVE}\n\n"
        f"PROFILE TEXT:\n{profile}\n\n"
        f"COVER LETTER TEXT:\n{cover}\n\n"
        f"Fix: banned words, parataxis, passive voice, surplus em dashes, banned openers.\n"
        f"Return JSON (no markdown):\n"
        '{{"NEW_PROFILE": "<corrected>", "COVER_LETTER": "<corrected or empty>"}}'
    )
    msg = client.messages.create(
        model="claude-sonnet-4-6", max_tokens=2048,
        messages=[{"role": "user", "content": style_prompt}],
    )
    resp = msg.content[0].text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", resp)
    if m:
        resp = m.group(1).strip()
    try:
        fix = json.loads(resp)
        if fix.get("NEW_PROFILE"):
            config["NEW_PROFILE"] = fix["NEW_PROFILE"]
        if fix.get("COVER_LETTER") and config.get("COVER_LETTER"):
            config["COVER_LETTER"] = fix["COVER_LETTER"]
        print("  Style pass applied.")
    except (json.JSONDecodeError, KeyError):
        print("  WARNING: Style pass returned unexpected response -- skipping.")

    profile = config.get("NEW_PROFILE", "")
    cover = config.get("COVER_LETTER", "") or ""
    if lang == "DA":
        check_prompt = (
            "Native Danish expert. Review these texts for natural standard Danish.\n\n"
            f"PROFILE:\n{profile}\n\nCOVER LETTER:\n{cover}\n\n"
            "Check: non-Danish words, invented words, anglicisms, unnatural phrasing.\n"
            'No issues: {"ok": true, "NEW_PROFILE": null, "COVER_LETTER": null}\n'
            'Issues found: {"ok": false, "NEW_PROFILE": "<corrected>", "COVER_LETTER": "<corrected>"}\n'
            "Return ONLY raw JSON."
        )
    else:
        check_prompt = (
            "Native English editor. Review for naturalness and idiom.\n\n"
            f"PROFILE:\n{profile}\n\nCOVER LETTER:\n{cover}\n\n"
            "Check: non-idiomatic phrasing, banned AI phrases, passive voice.\n"
            'No issues: {"ok": true, "NEW_PROFILE": null, "COVER_LETTER": null}\n'
            'Issues found: {"ok": false, "NEW_PROFILE": "<corrected>", "COVER_LETTER": "<corrected>"}\n'
            "Return ONLY raw JSON."
        )
    msg = client.messages.create(
        model="claude-sonnet-4-6", max_tokens=2048,
        messages=[{"role": "user", "content": check_prompt}],
    )
    resp = msg.content[0].text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", resp)
    if m:
        resp = m.group(1).strip()
    try:
        check = json.loads(resp)
        if not check.get("ok", True):
            if check.get("NEW_PROFILE"):
                config["NEW_PROFILE"] = check["NEW_PROFILE"]
                print(f"  Language fix applied to profile ({lang}).")
            if check.get("COVER_LETTER"):
                config["COVER_LETTER"] = check["COVER_LETTER"]
                print(f"  Language fix applied to cover letter ({lang}).")
        else:
            print(f"  Language check passed ({lang}).")
    except (json.JSONDecodeError, KeyError):
        print("  WARNING: Language check returned unexpected response -- skipping.")
    return config


# -- Quality gate -------------------------------------------------------------

_BANNED_WORDS_SCAN = [
    "delve", "tapestry", "testament", "vibrant", "pivotal", "crucial",
    "intricate", "meticulous", "bolster", "garner", "underscore",
    "multifaceted", "foster", "leverage", "utilize", "commence",
    "facilitate", "encompass", "paramount", "groundbreaking", "cutting-edge",
    "transformative", "seamless", "comprehensive", "endeavor", "harnessing",
    "spearheading", "showcasing", "highlighting", "emphasizing", "unprecedented",
    "synergy", "empower", "elevate", "streamline", "supercharge",
]
_STANDALONE_TRAIT_PATTERNS = [
    r"\bstrategisk\b(?!\s+\w+ed\b)",
    r"\bresultatorienteret\b",
    r"\bstrukturer[et]\b(?=[\s.,])",
    r"\bansvarsbevidst\b",
    r"\bdetail-oriented\b",
    r"\bresults-oriented\b",
    r"\bself-motivated\b",
    r"\bteam player\b",
]
_BANNED_PHRASES_SCAN = [
    "in today's", "it's worth noting", "it's important to note",
    "at its core", "in the realm of", "when it comes to", "a testament to",
    "at the end of the day", "the bottom line is", "in a nutshell",
    "in conclusion", "moreover,", "furthermore,", "additionally,",
    "interestingly,", "notably,", "importantly,", "indeed,",
    "rarely does a position match", "this role aligns perfectly",
    "perfect fit", "perfect match", "dream role", "dream job",
]
_PORTAL_ARTIFACTS = [
    "apply now", "log in to apply", "back to jobs", "create an account",
    "job alert", "share this job", "similar jobs", "easy apply",
]


def validate_output(config: dict, job_text: str,
                    client: anthropic.Anthropic,
                    jd_intelligence: dict = None) -> list:
    failures = []
    lang = config.get("LANG", "")
    profile = config.get("NEW_PROFILE", "") or ""
    cover = config.get("COVER_LETTER", "") or ""
    combined = (profile + " " + cover).lower()
    profile_words = profile.split()

    # -- 1. Required fields --
    if lang not in ("EN", "DA"):
        failures.append(f"LANG invalid: {lang!r} (must be EN or DA)")
    if not isinstance(config.get("PHOTO"), bool):
        failures.append(f"PHOTO is not boolean: {config.get('PHOTO')!r}")
    if not config.get("ROLE", "").strip():
        failures.append("ROLE is empty")
    if not config.get("COMPANY", "").strip():
        failures.append("COMPANY is empty")
    if not config.get("CITATION_QUOTE", "").strip():
        failures.append("CITATION_QUOTE is empty")
    if not config.get("CITATION_AUTHOR", "").strip():
        failures.append("CITATION_AUTHOR is empty")

    # -- 2. Profile length (30-220 words) --
    if len(profile_words) < 30:
        failures.append(f"Profile too short: {len(profile_words)} words (min 30)")
    if len(profile_words) > 220:
        failures.append(f"Profile too long: {len(profile_words)} words (max 220)")

    # -- 3. Cover letter present when required --
    if config.get("COVER_LETTER_REQUIRED") and not cover.strip():
        failures.append("COVER_LETTER_REQUIRED=true but cover letter is empty/null")

    # -- 4. First-person voice --
    first_name_lower = CANDIDATE_FIRST_NAME.lower()
    third_person_count = combined.count(first_name_lower)
    if third_person_count > 0:
        failures.append(
            f"Third-person detected: '{CANDIDATE_FIRST_NAME}' appears {third_person_count}x "
            "(must be first person throughout)"
        )
    pronoun_hits = len(re.findall(r"\b(he|his|him|han|hans)\b", combined))
    if pronoun_hits > 0:
        failures.append(
            f"Third-person pronouns ({pronoun_hits}x: he/his/him/han/hans) -- use first person"
        )

    # -- 5. Profile must not open with bare I/Jeg --
    first_word = profile.strip().split()[0] if profile.strip() else ""
    if first_word in ("I", "Jeg"):
        failures.append(
            f"Profile opens with {first_word!r} -- must start with noun phrase or clause"
        )

    # -- 6. Language mismatch heuristic --
    da_markers = ["og", "med", "er", "til", "som", "ikke", "af", "en", "det",
                  "jeg", "min", "mit", "mine", "har", "ved", "for"]
    en_markers = ["and", "with", "is", "for", "as", "not", "of", "the", "my",
                  "have", "been", "work", "skills", "experience"]
    profile_lower = profile.lower()
    da_score = sum(1 for w in da_markers if " " + w + " " in profile_lower)
    en_score = sum(1 for w in en_markers if " " + w + " " in profile_lower)
    if lang == "DA" and en_score > da_score + 3:
        failures.append(f"Language mismatch: LANG=DA but profile looks English")
    if lang == "EN" and da_score > en_score + 3:
        failures.append(f"Language mismatch: LANG=EN but profile looks Danish")

    # -- 7. Profile sentence count (3-5) --
    sentences = [s.strip() for s in re.split(r"[.!?]+", profile) if len(s.strip()) > 10]
    if len(sentences) < 3:
        failures.append(f"Profile has only {len(sentences)} sentences (need 3-5)")
    if len(sentences) > 5:
        failures.append(f"Profile has {len(sentences)} sentences (max 5)")

    # -- 8. Anti-AI vocabulary --
    vocab_hits = [w for w in _BANNED_WORDS_SCAN if w in combined]
    if vocab_hits:
        failures.append(f"Banned vocabulary: {', '.join(vocab_hits[:6])}")
    phrase_hits = [p for p in _BANNED_PHRASES_SCAN if p in combined]
    if phrase_hits:
        failures.append(f"Banned phrases: {', '.join(phrase_hits[:4])}")

    # -- 9. No leftover placeholders or portal artifacts --
    for placeholder in ["[TAILORED_PROFILE]", "[CITATION_QUOTE]", "[INSERT]", "TBD", "..."]:
        if placeholder in profile or placeholder in cover:
            failures.append(f"Placeholder text found: {placeholder!r}")
    for artifact in _PORTAL_ARTIFACTS:
        if artifact in combined:
            failures.append(f"Job portal artifact in output: {artifact!r}")

    # -- 10. Citation author format --
    author = config.get("CITATION_AUTHOR", "")
    if author and not re.match(r"^--\s+[A-Z][a-z]", author):
        failures.append(f"CITATION_AUTHOR format wrong: {author!r} (must be '-- Firstname Lastname')")

    # -- 11. Potentialkæden: weak verb check --
    _weak_verb_patterns = [
        r'\bansvarlig for\b', r'\bdeltog i\b', r'\bvar med til\b',
        r'\bresponsible for\b', r'\bparticipated in\b', r'\bassisted with\b',
        r'\bworked on\b', r'\bcontributed to\b', r'\binvolved in\b',
    ]
    weak_hits = [p for p in _weak_verb_patterns if re.search(p, profile.lower())]
    if weak_hits:
        failures.append(
            f"Potentialkæden violation: weak verb(s) in profile ({', '.join(weak_hits[:3])}). "
            "Replace with action verbs that show behavior + effect."
        )

    # -- 12. ATS keyword coverage --
    if jd_intelligence:
        ats_keywords = jd_intelligence.get("ats_keywords", [])
        if ats_keywords:
            missing = [kw for kw in ats_keywords if kw.lower() not in combined]
            coverage = (len(ats_keywords) - len(missing)) / len(ats_keywords)
            print(f"  ATS coverage: {coverage:.0%} ({len(ats_keywords) - len(missing)}/{len(ats_keywords)} keywords)")
            if coverage < 0.40:
                failures.append(
                    f"ATS coverage critically low: {coverage:.0%}. Missing: {', '.join(missing[:5])}"
                )
            elif missing:
                print(f"  ATS keywords missing (non-blocking): {', '.join(missing[:4])}")

    # -- 13-14. Recruiter simulation + citation --
    print("  Running recruiter simulation...")
    cover_preview = cover[:800] if cover else "(no cover letter)"
    recruiter_prompt = (
        f"You are a senior recruiter doing a 30-second CV + cover letter review.\n\n"
        f"JOB POSTING (first 1500 chars):\n{job_text[:1500]}\n\n"
        f"CANDIDATE PROFILE:\n{profile}\n\n"
        f"COVER LETTER (first 800 chars):\n{cover_preview}\n\n"
        f"CITATION: {config.get('CITATION_QUOTE', '')} -- {config.get('CITATION_AUTHOR', '')}\n\n"
        "Answer:\n"
        "Q1 VERDICT: shortlist / maybe / reject + one sentence reason.\n"
        "Q2 WEAKEST POINT: one sentence.\n"
        "Q3 CITATION: is the quote real and correctly attributed?\n\n"
        'Return ONLY: {"verdict": "shortlist|maybe|reject", "verdict_reason": "...", '
        '"weakest_point": "...", "citation_ok": true_or_false, "citation_issue": "..."}'
    )
    try:
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=600,
            messages=[{"role": "user", "content": recruiter_prompt}],
        )
        resp = msg.content[0].text.strip()
        m2 = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", resp)
        if m2:
            resp = m2.group(1).strip()
        sim = json.loads(resp)
        verdict = sim.get("verdict", "maybe").lower()
        reason  = sim.get("verdict_reason", "")
        weak    = sim.get("weakest_point", "")
        print(f"  Recruiter verdict: {verdict.upper()} -- {reason}")
        if weak:
            print(f"  Weakest point: {weak}")
        if verdict == "reject":
            failures.append(f"Recruiter simulation: REJECT -- {reason}. Weakest: {weak}")
        elif verdict == "maybe":
            print("  WARNING: Recruiter verdict is MAYBE (not a hard fail -- will proceed)")
        if not sim.get("citation_ok", True):
            failures.append(f"Citation may be hallucinated: {sim.get('citation_issue', '')}")
        else:
            print("  Citation verified OK")
    except Exception as exc:
        print(f"  WARNING: Recruiter simulation failed ({exc}) -- skipping.")

    return failures


# -- Cover letter detection ---------------------------------------------------

def detect_cover_letter_required(text: str) -> bool:
    lower = text.lower()
    if "ansøgning" in lower and "cv" in lower:
        print("  [CL-DETECT] Found 'ansøgning' + 'cv' -- cover letter required.")
        return True
    if "application" in lower and "cv" in lower:
        print("  [CL-DETECT] Found 'application' + 'cv' -- cover letter required.")
        return True
    for signal in ["cover letter", "covering letter", "letter of motivation",
                   "ansøgningsbrev", "motivationsbrev", "motiveret ansøgning"]:
        if signal in lower:
            print(f"  [CL-DETECT] Explicit signal: {signal!r}")
            return True
    return False


# -- DEFAULT mode -------------------------------------------------------------

def generate_default_profiles(client: anthropic.Anthropic,
                              candidate_profile: str) -> dict:
    prompt = f"""You are helping {CANDIDATE_FULL_NAME} create a generic, always-ready CV profile
paragraph for cold applications and networking -- not tailored to any specific role.

CANDIDATE PROFILE (use as source of truth -- do not fabricate):
{candidate_profile}

{WRITING_STYLE_DIRECTIVE}

Generate TWO versions of a generic 4-sentence CV profile in FIRST PERSON:
1. English (EN): natural, professional English
2. Danish (DA): natural, standard written Danish

Requirements for EACH version:
- EXACTLY 4 sentences, clearly varied in length
- Must NOT start with bare "I" or "Jeg"
- First person throughout
- Cover the candidate's core strengths drawn from the profile above
- No role-specific tailoring; no banned vocabulary

Return ONLY this JSON (no markdown):
{{"en": "<4-sentence EN profile>", "da": "<4-sentence DA profile>"}}"""

    print("  Calling Claude API (sonnet) for DEFAULT profiles...")
    msg = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    resp = msg.content[0].text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", resp)
    if m:
        resp = m.group(1).strip()
    try:
        return json.loads(resp)
    except json.JSONDecodeError as exc:
        print(f"ERROR: DEFAULT profile generation returned invalid JSON.\nRaw:\n{resp}")
        raise exc


# -- Main ---------------------------------------------------------------------

def main():
    job_input       = os.environ.get("JOB_INPUT", "").strip()
    role_preference = os.environ.get("ROLE_PREFERENCE", "").strip()

    if not job_input:
        print("ERROR: JOB_INPUT environment variable is empty.")
        sys.exit(1)

    print(f"\n{'='*60}")
    print("  analyze_job.py -- Job Application Analyzer")
    print(f"{'='*60}")
    print(f"  Input: {job_input[:120]}{'...' if len(job_input) > 120 else ''}")

    candidate_profile = _load_profile()
    print(f"  Profile: {len(candidate_profile):,} chars loaded.")

    if job_input.upper() == "DEFAULT":
        print("\n  DEFAULT mode -- generating generic EN and DA CV profiles...")
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            print("ERROR: ANTHROPIC_API_KEY not set.")
            sys.exit(1)
        client = anthropic.Anthropic(api_key=api_key)
        profiles = generate_default_profiles(client, candidate_profile)

        script_dir = os.path.dirname(os.path.abspath(__file__))
        en_path = os.path.join(script_dir, "profile_default_EN.txt")
        da_path = os.path.join(script_dir, "profile_default_DA.txt")
        with open(en_path, "w", encoding="utf-8") as f:
            f.write(profiles["en"].strip() + "\n")
        with open(da_path, "w", encoding="utf-8") as f:
            f.write(profiles["da"].strip() + "\n")
        print("  Written: profile_default_EN.txt")
        print("  Written: profile_default_DA.txt")

        config = {
            "MODE": "DEFAULT",
            "ROLE": "Generic CV",
            "COMPANY": "Generic",
            "LANG": "EN",
            "PHOTO": True,
            "COVER_LETTER_REQUIRED": False,
            "NEW_PROFILE": profiles["en"],
            "NEW_PROFILE_DA": profiles["da"],
            "COVER_LETTER": None,
            "CITATION_QUOTE": "",
            "CITATION_AUTHOR": "",
            "_DETECTED_DOMAINS": ["general"],
        }
        config_path = os.path.join(script_dir, "config.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        print("  Done.\n")
        sys.exit(0)

    if re.match(r"https?://", job_input, re.IGNORECASE):
        print("  Detected URL -- fetching posting...")
        job_text = fetch_url(job_input)
    else:
        print("  Using provided text as job description.")
        job_text = job_input

    detected_domains = detect_domains(job_text)
    print(f"  Detected domains: {', '.join(detected_domains)}")

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not set.")
        sys.exit(1)
    client = anthropic.Anthropic(api_key=api_key)

    print("\n  [Step 1/3] JD intelligence extraction...")
    role_analysis = pre_analyze_roles(job_text, candidate_profile, client)
    roles     = role_analysis.get("roles_found", [])
    selected  = role_analysis.get("selected_role", "")
    ats_kws   = role_analysis.get("ats_keywords", [])
    reqs      = role_analysis.get("primary_requirements", [])
    strengths = role_analysis.get("candidate_strengths", [])
    gaps      = role_analysis.get("candidate_gaps", [])

    if roles:
        print(f"  Roles found: {len(roles)}")
        for r in roles:
            marker = " <-- selected" if r["title"] == selected else ""
            print(f"    [{r['fit_score']}/10] {r['title']}{marker}")
    if ats_kws:
        print(f"  ATS keywords ({len(ats_kws)}): {', '.join(ats_kws)}")

    effective_role_pref = role_preference if role_preference else selected

    print("\n  [Step 2/3] Generating application content...")
    max_attempts = 3
    config = None
    failure_context = ""

    for attempt in range(1, max_attempts + 1):
        print(f"\n  Attempt {attempt}/{max_attempts}...")
        config = analyze_with_claude(
            job_text,
            role_preference=effective_role_pref,
            candidate_profile=candidate_profile,
            detected_domains=detected_domains,
            failure_context=failure_context,
            jd_intelligence=role_analysis,
        )

        if os.environ.get("REQUIRE_COVER_LETTER", "").lower() in ("true", "1", "yes"):
            if not config.get("COVER_LETTER_REQUIRED"):
                config["COVER_LETTER_REQUIRED"] = True

        if not config.get("COVER_LETTER_REQUIRED"):
            if detect_cover_letter_required(job_text):
                config["COVER_LETTER_REQUIRED"] = True

        config = fix_language_and_cover_letter(client, config)

        print("\n  [Step 3/3] Quality gate...")
        failures = validate_output(config, job_text, client, jd_intelligence=role_analysis)

        if not failures:
            print(f"  Quality gate: PASSED (attempt {attempt})")
            break
        print(f"  Quality gate: FAILED -- {len(failures)} issue(s)")
        for f in failures:
            print(f"    FAIL: {f}")
        failure_context = "\n".join(f"- {f}" for f in failures)
        if attempt == max_attempts:
            print("\n  ERROR: Output failed quality gate after all attempts.")
            print("  Writing best-available config anyway for debugging.")
            break
        print("  Retrying...\n")

    config["_DETECTED_DOMAINS"] = detected_domains
    if roles:
        config["_ROLE_ANALYSIS"] = role_analysis

    print(f"\n{'--'*30}")
    print(f"  Role:         {config.get('ROLE', '')}")
    print(f"  Company:      {config.get('COMPANY', '')}")
    print(f"  Language:     {config.get('LANG', '')}")
    print(f"  Cover letter: {'YES' if config.get('COVER_LETTER') else 'not required'}")
    print(f"{'--'*30}\n")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    print(f"  config.json written.")
    print("  Done.\n")


if __name__ == "__main__":
    main()
