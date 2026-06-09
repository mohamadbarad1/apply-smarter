#!/usr/bin/env python3
"""
apply_linux.py — Generates tailored CV and optional cover letter from config.json

Reads config.json (produced by analyze_job.py) and:
  1. Creates 01Opfordret/{ROLE} - {COMPANY}/
  2. Copies the right template  (EN/DA × photo/no-photo)
  3. Replaces [TAILORED_PROFILE] with the tailored profile text
  4. Smart page break: re-places the break at the optimal paragraph boundary
     based on estimated rendered content heights (not hardwired)
  5. If cover letter required: copies template and fills all placeholders
  6. Converts .docx → PDF via Google Drive API (Word-quality rendering)
     Falls back to LibreOffice if GOOGLE_SERVICE_ACCOUNT_JSON is not set.

Linux/GitHub Actions compatible.
Preferred: set GOOGLE_SERVICE_ACCOUNT_JSON secret in GitHub → Word-quality PDFs.
Fallback:  LibreOffice (installed in the workflow) → acceptable but lower quality.
"""

import os
import sys
import json
import shutil
import re
import math
import subprocess
from copy import deepcopy
from datetime import date as _date
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


# ── Load config.json ──────────────────────────────────────────────────────────

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(SCRIPT_DIR, "config.json")

if not os.path.exists(config_path):
    print("ERROR: config.json not found. Run analyze_job.py first.")
    sys.exit(1)

with open(config_path, encoding="utf-8") as f:
    cfg = json.load(f)

ROLE             = cfg["ROLE"]
COMPANY          = cfg["COMPANY"]
LANG             = cfg["LANG"]                   # "EN" or "DA"
PHOTO            = cfg["PHOTO"]                  # bool
COVER_LETTER_REQ = cfg["COVER_LETTER_REQUIRED"]  # bool
NEW_PROFILE      = cfg["NEW_PROFILE"]
COVER_LETTER     = cfg.get("COVER_LETTER")       # str or None
CITATION_QUOTE   = cfg.get("CITATION_QUOTE", "")
CITATION_AUTHOR  = cfg.get("CITATION_AUTHOR", "")


# ── Personalise this (one line to change) ────────────────────────────────────
# Used in output filenames and to locate your .docx templates in Templates/.
# Must match the name used in your template filenames — see Templates/README.md.
CANDIDATE_NAME = "YourName"


# ── Paths ─────────────────────────────────────────────────────────────────────

TMPL    = os.path.join(SCRIPT_DIR, "Templates")
_folder = re.sub(r'[<>:"/\\|?*]', "-", f"{ROLE} - {COMPANY}")
DEST_D  = os.path.join(SCRIPT_DIR, "01Opfordret", _folder)

_cv_map = {
    ("EN", True):  os.path.join(TMPL, f"CV_{CANDIDATE_NAME}_EN_photo.docx"),
    ("EN", False): os.path.join(TMPL, f"CV_{CANDIDATE_NAME}_EN.docx"),
    ("DA", True):  os.path.join(TMPL, f"CV_{CANDIDATE_NAME}_DA_photo.docx"),
    ("DA", False): os.path.join(TMPL, f"CV_{CANDIDATE_NAME}_DA.docx"),
}
_cl_map = {
    "EN": os.path.join(TMPL, f"CoverLetter_{CANDIDATE_NAME}_EN.docx"),
    "DA": os.path.join(TMPL, f"Ansoegning_{CANDIDATE_NAME}_DA.docx"),
}

CV_TMPL = _cv_map[(LANG, PHOTO)]
CL_TMPL = _cl_map[LANG]

_cv_fname = f"00CV_{CANDIDATE_NAME}_{LANG}.docx"
_cl_fname = (
    f"00CoverLetter_{CANDIDATE_NAME}_EN.docx"
    if LANG == "EN"
    else f"00Ansøgning_{CANDIDATE_NAME}_DA.docx"
)

CV_DEST = os.path.join(DEST_D, _cv_fname)
CL_DEST = os.path.join(DEST_D, _cl_fname)

# A4 content height (page 16838 dxa − top 576 − bottom 576)
PAGE_CONTENT_HEIGHT = 15686


# ── Placeholder replacement ───────────────────────────────────────────────────

def _replace_in_paras(paragraphs, placeholder: str, value: str) -> bool:
    PROFILE_KEY = "[TAILORED_PROFILE]"
    for para in paragraphs:
        if placeholder not in para.text:
            continue
        if placeholder == PROFILE_KEY:
            saved_rPr = None
            for run in para.runs:
                if PROFILE_KEY not in run.text and run.text.strip():
                    rpr = run._r.find(qn("w:rPr"))
                    if rpr is not None:
                        saved_rPr = deepcopy(rpr)
                    break
            for r_el in list(para._p.findall(qn("w:r"))):
                para._p.remove(r_el)
            new_r = OxmlElement("w:r")
            if saved_rPr is not None:
                new_r.append(saved_rPr)
            new_t = OxmlElement("w:t")
            new_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            new_t.text = value
            new_r.append(new_t)
            para._p.append(new_r)
            return True
        else:
            for run in para.runs:
                if placeholder in run.text:
                    run.text = run.text.replace(placeholder, value)
                    return True
    return False


def replace_placeholder(doc_path: str, replacements: dict) -> None:
    doc = Document(doc_path)
    for placeholder, value in replacements.items():
        found = _replace_in_paras(doc.paragraphs, placeholder, value)
        if not found:
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if _replace_in_paras(cell.paragraphs, placeholder, value):
                            found = True
                            break
        if not found:
            print(f"  WARNING: '{placeholder}' not found in {os.path.basename(doc_path)}")
    doc.save(doc_path)


# ── Smart page break ──────────────────────────────────────────────────────────

def _estimate_para_height(p, content_width_dxa: int, profile_text: str = "") -> int:
    """
    Estimate the rendered height of a paragraph in dxa.
    Uses font size, spacing, and text length to approximate line count.
    """
    pPr = p._p.find(qn("w:pPr"))
    text = p.text.strip()

    sz_els = p._p.findall(".//" + qn("w:sz"))
    sz_half = int(sz_els[0].get(qn("w:val"))) if sz_els else 18
    if sz_half <= 2:
        return 0
    font_pt = sz_half / 2.0

    sp = pPr.find(qn("w:spacing")) if pPr is not None else None
    before = int(sp.get(qn("w:before")) or 0) if sp is not None else 0
    after  = int(sp.get(qn("w:after"))  or 0) if sp is not None else 0

    if not text:
        return before + after + int(font_pt * 20 * 0.3)

    line_h = font_pt * 20.0 * 1.15
    char_w_dxa = font_pt * (1440.0 / 72.0) * 0.55
    chars_per_line = max(1, content_width_dxa / char_w_dxa)
    n_lines = max(1, math.ceil(len(text) / chars_per_line))

    return int(before + after + n_lines * line_h)


def smart_page_break(doc_path: str) -> None:
    """
    Remove any hardwired page break from the template, then insert a new one
    at the paragraph boundary closest to half the total content height.
    Only bold job-title paragraphs (spacing before=160) are eligible as targets.
    """
    doc = Document(doc_path)
    table = doc.tables[0]
    left_cell = table.cell(0, 0)
    content_w = 7170  # dxa

    removed = 0
    for p in list(left_cell.paragraphs):
        for r in list(p._p.findall(qn("w:r"))):
            for br in r.findall(qn("w:br")):
                if br.get(qn("w:type")) == "page":
                    p._p.getparent().remove(p._p)
                    removed += 1
                    break
    if removed:
        print(f"  Smart break: removed {removed} template page-break paragraph(s)")

    paras = left_cell.paragraphs
    heights = [_estimate_para_height(p, content_w) for p in paras]
    total_h = sum(heights)
    target_h = total_h / 2.0

    candidates = []
    cumulative = 0
    for i, p in enumerate(paras):
        pPr = p._p.find(qn("w:pPr"))
        sp  = pPr.find(qn("w:spacing")) if pPr is not None else None
        before = sp.get(qn("w:before")) if sp is not None else None
        runs = p._p.findall(qn("w:r"))
        is_title = (
            before == "160"
            and bool(runs)
            and any(
                r.find(qn("w:rPr")) is not None
                and r.find(qn("w:rPr")).find(qn("w:b")) is not None
                for r in runs
            )
        )
        if is_title:
            candidates.append((i, cumulative))
        cumulative += heights[i]

    eligible = candidates[2:]

    if not eligible:
        print("  Smart break: not enough job entries to break — skipping.")
        doc.save(doc_path)
        return

    best_i, best_h_before = min(eligible, key=lambda x: abs(x[1] - target_h))
    best_para = paras[best_i]

    bp = OxmlElement("w:p")
    bp_pPr = OxmlElement("w:pPr")
    bp_rPr_pPr = OxmlElement("w:rPr")
    sz_pPr = OxmlElement("w:sz"); sz_pPr.set(qn("w:val"), "2")
    bp_rPr_pPr.append(sz_pPr)
    bp_pPr.append(bp_rPr_pPr)
    bp.append(bp_pPr)

    bp_r = OxmlElement("w:r")
    bp_rPr = OxmlElement("w:rPr")
    sz_r = OxmlElement("w:sz"); sz_r.set(qn("w:val"), "2")
    bp_rPr.append(sz_r)
    bp_r.append(bp_rPr)
    br_el = OxmlElement("w:br"); br_el.set(qn("w:type"), "page")
    bp_r.append(br_el)
    bp.append(bp_r)

    best_para._p.addprevious(bp)

    pct = int(best_h_before / total_h * 100)
    print(f"  Smart break: page 1 ≈ {pct}% of content — break before "
          f"'{best_para.text[:45]}'")
    doc.save(doc_path)


# ── keepNext enforcement ──────────────────────────────────────────────────────

def fix_page_breaks(doc_path: str) -> None:
    """Ensure keepNext on all bold paragraphs so titles are never orphaned."""
    doc = Document(doc_path)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    if not para.text.strip():
                        continue
                    pPr = para._p.find(qn("w:pPr"))
                    if pPr is None:
                        pPr = OxmlElement("w:pPr")
                        para._p.insert(0, pPr)

                    sp = pPr.find(qn("w:spacing"))
                    before = sp.get(qn("w:before")) if sp is not None else None

                    runs = para._p.findall(qn("w:r"))
                    is_bold = bool(runs) and any(
                        r.find(qn("w:rPr")) is not None
                        and r.find(qn("w:rPr")).find(qn("w:b")) is not None
                        for r in runs
                    )

                    if is_bold:
                        if pPr.find(qn("w:keepNext")) is None:
                            pPr.insert(0, OxmlElement("w:keepNext"))
                        if before == "160":
                            if pPr.find(qn("w:keepLines")) is None:
                                pPr.insert(0, OxmlElement("w:keepLines"))
    doc.save(doc_path)


# ── PDF: Google Drive API (primary) ──────────────────────────────────────────

def to_pdf_gdrive(docx_path: str) -> str | None:
    """
    Convert .docx → PDF via Google Drive API.
    Requires GOOGLE_SERVICE_ACCOUNT_JSON env var.
    Returns PDF path on success, None on failure.
    """
    sa_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not sa_json:
        return None

    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        print("  WARNING: google-api-python-client not installed — falling back to LibreOffice.")
        return None

    try:
        sa_info = json.loads(sa_json)
        creds = service_account.Credentials.from_service_account_info(
            sa_info, scopes=["https://www.googleapis.com/auth/drive"],
        )
        drive = build("drive", "v3", credentials=creds, cache_discovery=False)

        fname = os.path.basename(docx_path)
        print(f"  GDrive: uploading {fname} …")

        media = MediaFileUpload(
            docx_path,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            resumable=False,
        )
        meta = {"name": fname, "mimeType": "application/vnd.google-apps.document"}
        uploaded = drive.files().create(body=meta, media_body=media, fields="id").execute()
        file_id = uploaded["id"]

        pdf_bytes = drive.files().export(
            fileId=file_id, mimeType="application/pdf"
        ).execute()
        drive.files().delete(fileId=file_id).execute()

        pdf_path = os.path.splitext(docx_path)[0] + ".pdf"
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        print(f"  PDF (Google Drive): {os.path.basename(pdf_path)}")
        return pdf_path

    except Exception as e:
        print(f"  WARNING: Google Drive PDF failed ({e})")
        return None


# ── PDF: LibreOffice (fallback) ───────────────────────────────────────────────

def to_pdf_libreoffice(docx_path: str) -> str | None:
    out_dir = os.path.dirname(docx_path)
    try:
        result = subprocess.run(
            ["libreoffice", "--headless", "--norestore",
             "--convert-to", "pdf", "--outdir", out_dir, docx_path],
            capture_output=True, text=True, errors="replace", timeout=120,
        )
        print(f"  LO stdout: {result.stdout.strip()[:300]}")
        if result.stderr.strip():
            print(f"  LO stderr: {result.stderr.strip()[:300]}")
        if result.returncode != 0:
            print(f"  WARNING: LibreOffice failed (rc={result.returncode}).")
            return None
        pdf_path = os.path.splitext(docx_path)[0] + ".pdf"
        if os.path.exists(pdf_path):
            print(f"  PDF (LibreOffice): {os.path.basename(pdf_path)}")
            return pdf_path
        print("  WARNING: PDF not found after LibreOffice conversion.")
        return None
    except FileNotFoundError:
        print("  WARNING: LibreOffice not found.")
        return None
    except subprocess.TimeoutExpired:
        print("  WARNING: LibreOffice timed out.")
        return None


def to_pdf(docx_path: str) -> str | None:
    """Try Google Drive first; fall back to LibreOffice."""
    pdf = to_pdf_gdrive(docx_path)
    if pdf:
        return pdf
    print("  Falling back to LibreOffice …")
    return to_pdf_libreoffice(docx_path)


# ── Date helpers ──────────────────────────────────────────────────────────────

_DA_MONTHS = [
    "januar", "februar", "marts", "april", "maj", "juni",
    "juli", "august", "september", "oktober", "november", "december",
]

def _fmt_date(lang: str) -> str:
    d = _date.today()
    if lang == "EN":
        return d.strftime("%B %d, %Y")
    return f"{d.day}. {_DA_MONTHS[d.month - 1]} {d.year}"


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"\n{'='*60}")
    print(f"  Applying: {ROLE} @ {COMPANY}  [{LANG}]  photo={PHOTO}")
    print(f"{'='*60}")

    os.makedirs(DEST_D, exist_ok=True)
    print(f"  Folder: 01Opfordret/{_folder}")

    # ── CV ────────────────────────────────────────────────────────────────────
    if not os.path.exists(CV_TMPL):
        print(f"ERROR: CV template not found: {CV_TMPL}")
        sys.exit(1)

    shutil.copy2(CV_TMPL, CV_DEST)
    print(f"  CV template copied: {_cv_fname}")

    cv_replacements = {"[TAILORED_PROFILE]": NEW_PROFILE}
    if CITATION_QUOTE:
        cv_replacements["[CITATION_QUOTE]"] = CITATION_QUOTE
    if CITATION_AUTHOR:
        cv_replacements["[CITATION_AUTHOR]"] = CITATION_AUTHOR
    replace_placeholder(CV_DEST, cv_replacements)
    print("  Profile injected." + (f"  Citation: {CITATION_AUTHOR}" if CITATION_AUTHOR else ""))

    smart_page_break(CV_DEST)
    fix_page_breaks(CV_DEST)
    to_pdf(CV_DEST)

    # ── Cover letter ──────────────────────────────────────────────────────────
    print(f"  Cover letter required: {COVER_LETTER_REQ}")
    print(f"  Cover letter text present: {bool(COVER_LETTER)}")

    if COVER_LETTER_REQ and not COVER_LETTER:
        print("  ERROR: Cover letter required but no text generated — check analyze_job.py output.")

    if COVER_LETTER:
        if not os.path.exists(CL_TMPL):
            print(f"  WARNING: Cover letter template not found: {CL_TMPL}. Skipping.")
        else:
            shutil.copy2(CL_TMPL, CL_DEST)
            print(f"  Cover letter template copied: {_cl_fname}")

            date_str = _fmt_date(LANG)
            pos_ph  = "[POSITION]"  if LANG == "EN" else "[STILLING]"
            comp_ph = "[COMPANY]"   if LANG == "EN" else "[VIRKSOMHED]"
            date_ph = "[DATE]"      if LANG == "EN" else "[DATO]"
            name_ph = None          if LANG == "EN" else "[NAVN]"

            replacements = {
                "[TAILORED_COVER_LETTER]": COVER_LETTER,
                pos_ph:  ROLE,
                comp_ph: COMPANY,
                date_ph: date_str,
            }
            if name_ph:
                replacements[name_ph] = "ansættelsesudvalget"

            replace_placeholder(CL_DEST, replacements)
            print("  Cover letter placeholders filled.")
            to_pdf(CL_DEST)
    else:
        print("  No cover letter text available — skipped.")

    print(f"\n  Done. Files in: 01Opfordret/{_folder}/\n")


if __name__ == "__main__":
    main()
