# Templates

Place your master CV and cover letter `.docx` files here.
The pipeline picks the right file based on language and photo preference.

---

## Required files

Name your files exactly as shown, replacing `YourName` with the same value
you set in `CANDIDATE_NAME` at the top of `apply_linux.py`.

| File | Used when |
|---|---|
| `CV_YourName_EN.docx` | English CV, no photo |
| `CV_YourName_EN_photo.docx` | English CV, with photo |
| `CV_YourName_DA.docx` | Danish CV, no photo |
| `CV_YourName_DA_photo.docx` | Danish CV, with photo |
| `CoverLetter_YourName_EN.docx` | English cover letter |
| `Ansoegning_YourName_DA.docx` | Danish cover letter |

You don't need all six — only the languages you plan to apply in.
If a file is missing and the pipeline tries to use it, it will exit with a clear error.

---

## Template placeholders

Your `.docx` files must contain these exact placeholder strings.
The pipeline replaces them at run time.

### CV templates

| Placeholder | Replaced with |
|---|---|
| `[TAILORED_PROFILE]` | Generated profile paragraph (tailored to the job) |
| `[CITATION_QUOTE]` | Optional pull-quote (leave the placeholder in; it's removed if unused) |
| `[CITATION_AUTHOR]` | Attribution for the pull-quote |

The `[TAILORED_PROFILE]` placeholder should be inside a paragraph styled exactly
like the surrounding body text — the pipeline preserves the paragraph's formatting.

### Cover letter templates

| Placeholder | Replaced with |
|---|---|
| `[COVER_LETTER]` | Full generated cover letter text |
| `[ROLE]` | Job title extracted from the posting |
| `[COMPANY]` | Company name extracted from the posting |
| `[DATE]` | Today's date (formatted for the letter) |

---

## Tips

- Design your templates in Microsoft Word. LibreOffice renders them on the server,
  so avoid complex formatting that Word and LibreOffice handle differently.
- Use standard fonts (Calibri, Arial, Times New Roman) — they're available on the server.
- Keep the `[TAILORED_PROFILE]` paragraph in a consistent style; the smart page-break
  algorithm uses paragraph heights to find the optimal split point.
- The pipeline creates one output folder per application:
  `01Opfordret/{Role} - {Company}/` containing the filled `.docx` and `.pdf`.
