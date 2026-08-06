# Auto job apply (LinkedIn)

Automation for LinkedIn **Jobs** search. Two entry scripts: one **applies** to postings; the other **only scrapes** hiring/outreach contacts—**no applications**.

### Tech stack

- **Selenium + Chrome** — drives the browser like a real user
- **undetected-chromedriver** — optional stealth mode (`stealth_mode` in settings)
- **openpyxl** — Excel logging (applied history + HR scrape)
- **Groq** — auto-answers unknown Easy Apply questions (no manual pause)
- **python-dotenv** — loads `GROQ_API_KEY` from `.env`
- Optional: OpenAI / DeepSeek / Gemini clients, Flask CSV UI, resume helpers

---

## Quick comparison

| | **`runAiBot.py`** | **`hrAiBot.py`** |
|---|-------------------|------------------|
| **Purpose** | Walk search results, open each job, and **Easy Apply** (or collect **external apply** links). | Same search + filters, but **never** clicks Apply—only **reads** the job page and saves HR / “reach out” data. |
| **Output** | Appends to **`all excels/all_applied_applications_history.csv`** and syncs **`.xlsx`**; failures go to `all_failed_applications_history.csv`. | Appends to **`all excels/ai_hr_info_list.xlsx`**. |
| **LinkedIn impact** | Submits applications (where Easy Apply succeeds) or opens external sites. | Read-only scraping; lower risk, no application quota use. |
| **Speed tuning** | `click_gap`, `application_gap`, Easy Apply pacing in `config/settings.py`. | **`hr_ai_bot_click_gap`** only. |
| **Depends on** | Main apply runner. | Imports login/filter helpers from `runAiBot`. |

---

## Install

1. **Python 3.10+** on PATH, and **Google Chrome** installed.
2. Prefer the project venv at the repo root (`../env`), or create one:

   ```bash
   cd Auto-job-apply-backup
   .\env\Scripts\Activate.ps1
   cd Automated_job_applier_linkedIn
   pip install -r requirements.txt
   ```

3. **ChromeDriver** — with `stealth_mode = True` in `config/settings.py`, undetected-chromedriver usually manages it. Otherwise install a matching [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/) driver.

---

## Groq setup (unknown Easy Apply questions)

When a form question is **not** already covered in `config/questions.py`, the bot calls a **Groq agent** (`modules/ai/groqNewQuestion.py`) instead of pausing for a human answer.

1. Copy `.env.example` → `.env` in `Automated_job_applier_linkedIn/`.
2. Set your key from [console.groq.com](https://console.groq.com/):

   ```env
   GROQ_API_KEY=gsk_your_groq_key_here
   # optional:
   # GROQ_MODEL=llama-3.3-70b-versatile
   # GROQ_RESUME_PATH=resume (1).md
   ```

3. Keep `pause_at_failed_question = True` in `config/questions.py` so the learn-and-save path runs (it no longer shows a type-answer popup).

**Answer order (token-optimized)**

1. Exact match in `custom_question_answers` / profile fields in `questions.py` (no API call).
2. Groq tool `get_questions_context()` — profile + prior saved answers.
3. Groq tool `get_resume()` — only if questions.py is not enough (`resume (1).md` / `resume1.md`).
4. Answer is saved as `custom_question_answers['…'] = '…'` in `questions.py` for next time.

**Answer style (prompt rules)**

- Skill/tool familiarity not on the resume → soft Yes / “working knowledge…” (not a blunt No).
- Years thresholds (e.g. 8+ years), CTC, notice, visa → truthful from profile.
- Ethical/background (criminal record, conflicting other employment) → logical application-safe answers (usually **No** for criminal/other-job; **Yes** for background-check consent).

---

## `runAiBot.py` — apply runner

**What it does**

1. Validates config (`modules/validator.py` → `config/*`).
2. Starts Chrome (`modules/open_chrome.py`; stealth if enabled).
3. Logs into LinkedIn (`config/secrets.py`) or prompts for manual login.
4. For each term in `config/search.py` → `search_terms`: Jobs URL, filters, pagination.
5. Per job: skip if already applied / blacklisted / irrelevant; **Easy Apply** (or external apply).
6. Easy Apply answers come from `config/personals.py` / `config/questions.py`, then Groq for unknowns.
7. On success: appends **CSV + Excel**; at end of run, re-syncs `.xlsx` from CSV (so Excel stays current even if it was briefly locked).
8. Stops cleanly when LinkedIn shows **“You reached today’s Easy Apply limit.”**
9. Optional Easy Apply pacing via `easy_apply_min_duration_sec` / `easy_apply_max_duration_sec` (set both to `0` to disable).

**Run**

```bash
cd Automated_job_applier_linkedIn
python runAiBot.py
```

**Configure:** `config/personals.py`, `config/questions.py`, `config/search.py`, `config/secrets.py`, `config/settings.py`, and `.env` for Groq.

**Tip:** Keep `all_applied_applications_history.xlsx` **closed** while the bot runs so Excel can be updated. CSV is always written; Excel syncs when the file is free / at end of run.

---

## `hrAiBot.py` — HR & outreach scrape (no applies)

1. Same login + filters + pagination as `runAiBot`.
2. Extracts hiring contact + “people you can reach out to.”
3. Writes **`all excels/ai_hr_info_list.xlsx`** — never submits an application.

```bash
cd Automated_job_applier_linkedIn
python hrAiBot.py
```

Tune speed with `hr_ai_bot_click_gap` in `config/settings.py`.

---

## Outputs

| File | Written by |
|------|------------|
| `all excels/all_applied_applications_history.csv` | Every successful apply |
| `all excels/all_applied_applications_history.xlsx` | Same apply + end-of-run sync from CSV |
| `all excels/all_failed_applications_history.csv` | Failed Easy Apply attempts |
| `all excels/ai_hr_info_list.xlsx` | `hrAiBot.py` |
| `config/questions.py` → `custom_question_answers` | Groq / learned new questions |
| `logs/` | Debug HTML when Easy Apply modal discovery fails |

---

## Troubleshooting

| Issue | What to try |
|--------|-------------|
| Chrome / driver errors | `safe_mode = True`; update Chrome; toggle `stealth_mode`. |
| Groq not answering / `Incorrect API key` | Use a **Groq** key (`gsk_…`) in `.env` as `GROQ_API_KEY` (not an xAI Grok key). |
| `No module named 'dotenv'` / `groq` | Activate the project `env` and run `pip install -r requirements.txt`. |
| Excel looks empty / out of date | Open the **`.xlsx`**, not only the `.csv`. Close Excel during the run; end-of-run sync refreshes it. |
| Wrong Yes on ethical questions | Fix/remove the bad entry in `custom_question_answers` (saved answers are reused before Groq). Restart bot after prompt changes. |
| Daily Easy Apply limit | Bot detects the dialog, dismisses **Got it**, and stops the run. |
| Forms fail / LinkedIn flags automation | Raise `click_gap`, `application_gap`, Easy Apply duration settings; avoid very long uninterrupted sessions. |
| `hrAiBot` import errors | Run from **`Automated_job_applier_linkedIn`** so `runAiBot.py` is importable. |

---

## File map

- **`runAiBot.py`** — login, filters, job loop, Easy Apply, logging, daily-limit stop.
- **`hrAiBot.py`** — scrape-only HR/outreach export.
- **`config/`** — personals, questions, search, secrets, settings.
- **`modules/ai/groqNewQuestion.py`** — Groq tool-agent for unknown form questions.
- **`modules/applied_history_excel.py`** — CSV ↔ Excel auto-sync for applied jobs.
- **`modules/easy_apply_flow.py`** — Easy Apply modal find/refresh (shadow DOM / iframes).
- **`.env` / `.env.example`** — `GROQ_API_KEY` (do not commit `.env`).
- **`requirements.txt`** — pip dependencies.

---

## Optional: web UI for CSVs

**`app.py`** — small Flask app to browse applied-jobs CSVs under `all excels/`.

---

## Notes

- Respect LinkedIn’s terms of service and use conservative delays.
- LinkedIn login credentials live in **`config/secrets.py`** (keep private).
- Groq API key lives in **`.env`** (listed in `.gitignore`).
