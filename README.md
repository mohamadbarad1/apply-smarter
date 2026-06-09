# Job Application Pipeline

**What this does:** You paste a job posting (or its URL), and GitHub automatically generates a tailored CV and cover letter — with your profile paragraph rewritten to match the role — and delivers the finished files to your Google Drive.

No coding required once set up. The whole thing runs from your phone.

---

## How it works

```
You paste a job posting
        ↓
GitHub Actions runs (free, in the cloud)
        ↓
Claude AI reads the posting + your profile
        ↓
Writes a tailored profile paragraph and cover letter
        ↓
Fills your CV and cover letter Word templates
        ↓
Converts to PDF
        ↓
Syncs to your Google Drive folder
```

---

## Before you start — what you need

- A **GitHub account** (free): [github.com](https://github.com)
- An **Anthropic API key** (costs a few cents per application): [console.anthropic.com](https://console.anthropic.com)
- A **Google account** (for Drive delivery)
- Your CV and cover letter as Word (`.docx`) files — see [Templates/README.md](Templates/README.md)

---

## Setup — step by step

### Step 1 — Copy this repository to your GitHub account

1. Go to this repository on GitHub
2. Click the green **"Use this template"** button → **"Create a new repository"**
3. Name it something like `job-application-pipeline`
4. Set it to **Private** (your profile and CV templates will be in here)
5. Click **"Create repository"**

---

### Step 2 — Fill in your profile

Open `profile.md` in GitHub (click the file, then the pencil icon to edit).

Replace every section marked `[PLACEHOLDER]` with your own information — your job history, skills, education, and a short summary of who you are professionally.

The more detail you provide, the better Claude can tailor each application. Write naturally, as if explaining your career to a recruiter over coffee.

Click **"Commit changes"** when done.

---

### Step 3 — Add your CV and cover letter templates

Your `.docx` files need specific placeholder text so the pipeline knows where to insert the tailored content.

Read **[Templates/README.md](Templates/README.md)** — it explains exactly:
- What files to create and how to name them
- Which placeholder text to put in each file (e.g. `[TAILORED_PROFILE]`)

Once your files are ready, upload them to the `Templates/` folder in your GitHub repository:
1. Go to the `Templates/` folder
2. Click **"Add file"** → **"Upload files"**
3. Drag your `.docx` files in → **"Commit changes"**

---

### Step 4 — Get your Anthropic API key

1. Go to [console.anthropic.com](https://console.anthropic.com) and sign in (or create an account)
2. Click **"API Keys"** in the left menu → **"Create Key"**
3. Copy the key — it starts with `sk-ant-...`
4. Keep this somewhere safe; you won't be able to see it again

---

### Step 5 — Set up Google Drive sync (rclone)

This lets the pipeline deliver your finished files directly to a folder in your Google Drive.

**On Windows:**

1. Open PowerShell (press Win + X → "Windows PowerShell")
2. Install rclone:
   ```
   winget install Rclone.Rclone
   ```
3. Close and reopen PowerShell, then run:
   ```
   rclone config
   ```
4. Follow the prompts:
   - `n` → new remote
   - Name: `gdrive`
   - Storage type: type `drive` and press Enter
   - Client ID: press Enter (leave blank)
   - Client secret: press Enter (leave blank)
   - Scope: `1` (full access)
   - Root folder ID: press Enter (leave blank)
   - Service account file: press Enter (leave blank)
   - Edit advanced config: `n`
   - Auto config: `y` → a browser window opens → sign in with your Google account
   - Team Drive: `n`
   - Confirm: `y`
   - Quit: `q`

5. Copy your rclone config file contents:
   ```
   type $env:APPDATA\rclone\rclone.conf
   ```
   Select all the text that appears and copy it.

**On Mac:**

1. Install rclone: download from [rclone.org/downloads](https://rclone.org/downloads/) or run `brew install rclone`
2. Open Terminal and run `rclone config` — follow the same steps as above
3. Copy your config: `cat ~/.config/rclone/rclone.conf`

---

### Step 6 — Add secrets to GitHub

Your API key and rclone config are stored as encrypted secrets in GitHub — they're never visible in your code.

1. Go to your repository on GitHub
2. Click **Settings** (top menu) → **Secrets and variables** → **Actions**
3. Click **"New repository secret"** and add these two secrets:

| Secret name | Value |
|---|---|
| `ANTHROPIC_API_KEY` | Your API key from Step 4 (`sk-ant-...`) |
| `RCLONE_CONF` | The full contents of your rclone.conf file from Step 5 |

---

### Step 7 — Set your Google Drive folder path

Open `.github/workflows/apply.yml` in GitHub (click the file → pencil icon to edit).

Find this line near the bottom of the file (around line 148):

```
"gdrive:Applications/01Opfordret/${FOLDER}"
```

Change `Applications/01Opfordret` to the folder path in **your** Google Drive where you want applications delivered. For example:
- `gdrive:My Applications/01Opfordret` — if you have a folder called "My Applications"
- `gdrive:Career/Applications` — whatever works for your Drive structure

The folder will be created automatically if it doesn't exist.

Click **"Commit changes"** when done.

---

### Step 8 — Update your name

Open `apply_linux.py` in GitHub and find this line near the top:

```python
CANDIDATE_NAME = "YourName"
```

Change `YourName` to your name without spaces, e.g. `"JaneSmith"` or `"MohamadBarad"`.

This must match the filenames of your `.docx` templates — see [Templates/README.md](Templates/README.md).

Click **"Commit changes"** when done.

---

## Running the pipeline

Once set up, you run it like this — from your phone, tablet, or browser:

1. Go to your repository on GitHub
2. Click **"Actions"** (top menu)
3. Click **"Generate Job Application"** in the left list
4. Click **"Run workflow"** (top right)
5. Paste the job posting text (or URL) into the input box
6. Click **"Run workflow"**

The pipeline takes about 2–3 minutes. When it finishes, your files appear in your Google Drive folder.

> **LinkedIn jobs:** LinkedIn blocks automated access. Open the job in LinkedIn, select all the text, copy it, and paste the text directly instead of the URL.

---

## What gets generated

For each application, the pipeline creates a folder in your Google Drive:

```
YourDriveFolder/
  └── Data Analyst - Acme Corp/
        ├── 00CV_YourName_EN.docx      ← filled Word CV
        ├── 00CV_YourName_EN.pdf       ← PDF version
        ├── 00CoverLetter_YourName_EN.docx
        └── 00CoverLetter_YourName_EN.pdf
```

The `applications_log.csv` file in your GitHub repo also gets updated automatically with a log of every application.

---

## Running DEFAULT mode

Type `DEFAULT` (all caps) as the job input to regenerate a generic, non-tailored CV profile paragraph in both English and Danish. Useful after updating `profile.md` significantly.

---

## Costs

Each run uses the Anthropic Claude API. A typical application costs roughly **$0.05–0.15** depending on the length of the job posting and how many retry attempts the quality gate needs.

You can monitor usage at [console.anthropic.com](https://console.anthropic.com).

---

## Troubleshooting

**"ANTHROPIC_API_KEY not set"** → Check that the secret name is spelled exactly `ANTHROPIC_API_KEY` (all caps, no spaces).

**"CV template not found"** → The filename of your `.docx` in `Templates/` doesn't match `CANDIDATE_NAME` in `apply_linux.py`. They must be identical.

**"RCLONE_CONF secret not set — skipping Google Drive sync"** → The secret wasn't saved or was saved with the wrong name. Check Settings → Secrets → Actions.

**Files appear in GitHub Actions artifacts but not in Drive** → The rclone Drive path in `apply.yml` step 6 doesn't match your actual folder structure. Files are always saved as GitHub artifacts (Actions tab → your run → Artifacts) as a fallback.

**LinkedIn URL → instant failure** → Paste the job text instead of the URL.
