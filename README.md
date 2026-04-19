# Auto job apply (LinkedIn)

Automation for LinkedIn **Jobs** search. Two entry scripts do different jobs: one **applies** to postings; the other **only scrapes** hiring and outreach contacts into a spreadsheet—**no applications**.

---

## Quick comparison

| | **`runAiBot.py`** | **`hrAiBot.py`** |
|---|-------------------|------------------|
| **Purpose** | Walk search results, open each job, and **Easy Apply** (or collect **external apply** links). | Same search + filters, but **never** clicks Apply—only **reads** the job page and saves HR / “reach out” data. |
| **Output** | Appends rows to **`all excels/all_applied_applications_history.csv`** (and failures to `all excels/all_failed_applications_history.csv`). | Appends rows to **`all excels/ai_hr_info_list.xlsx`**. |
| **LinkedIn impact** | Submits applications (where Easy Apply succeeds) or opens external sites. | Read-only scraping; lower risk, no application quota use. |
| **Speed tuning** | Uses `click_gap`, `application_gap`, and **Easy Apply pacing** (`easy_apply_min_duration_sec` / `easy_apply_max_duration_sec` in `config/settings.py`). | Uses **`hr_ai_bot_click_gap`** only (smaller = faster between UI steps). |
| **Depends on** | `runAiBot` is the main runner; `hrAiBot` **imports** `apply_filters`, `check_blacklist`, `get_page_info`, login helpers from `runAiBot`. | Run from the same folder so imports resolve. |

---

## Install (Python packages)

1. **Python 3.10+** — Install from [python.org](https://www.python.org/downloads/) or the Microsoft Store. Ensure **Python is on your PATH** (install folder and its `Scripts` directory, e.g. `...\Python3xx\` and `...\Python3xx\Scripts\`).
2. **Google Chrome** — Install and keep it updated (default install location is fine).
3. From a terminal, **change into this project folder** (`Auto_job_applier_linkedIn`), then install everything declared in **`requirements.txt`**:

   ```bash
   cd Auto_job_applier_linkedIn
   pip install -r requirements.txt
   ```

   Optional: use a virtual environment first:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   That file pulls in **Selenium**, **undetected-chromedriver**, **PyAutoGUI**, **OpenAI** / **Gemini** clients, **openpyxl** (HR Excel), **Flask** (optional UI), resume helpers, etc. See `requirements.txt` for the full list and comments.

4. **ChromeDriver** — If `stealth_mode = True` in `config/settings.py`, the stack usually manages the driver for you. If you use plain Selenium (`stealth_mode = False`), install a matching [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/) driver or use `setup/windows-setup.bat` on Windows if you rely on that helper.

---

## `runAiBot.py` — apply runner

**What it does**

1. Validates configuration (`modules/validator.py` → `config/*`).
2. Starts Chrome via `modules/open_chrome.py` (normal Selenium or **undetected** Chrome if `stealth_mode` is on in `config/settings.py`).
3. Logs into LinkedIn (`config/secrets.py`: `username` / `password`) or prompts you to log in manually if needed.
4. Optionally initializes an **AI client** (`config/secrets.py`: `use_AI`, `ai_provider`) to extract skills from descriptions and answer free-text questions on forms.
5. For each term in **`config/search.py`** → `search_terms`, loads the Jobs search URL, runs **`apply_filters()`** (location, date posted, Easy Apply-only, etc.).
6. Paginates results (up to **`switch_number`** jobs per search term).
7. For each job: skips if already applied / blacklisted / bad description; **Easy Apply** fills answers from **`config/personals.py`** / **`config/questions.py`** and submits; otherwise may handle **external apply** depending on settings.
8. **Easy Apply pacing:** after a successful submit, optional sleep so the modal session lasts about **`easy_apply_min_duration_sec`–`easy_apply_max_duration_sec`** (default in settings). Set both to `0` to disable.

**Run**

```bash
cd Auto_job_applier_linkedIn
python runAiBot.py
```

**Configure:** `config/personals.py`, `config/questions.py`, `config/search.py`, `config/secrets.py`, `config/settings.py`.

---

## `hrAiBot.py` — HR & outreach scrape (no applies)

**What it does**

1. Validates config, opens LinkedIn, logs in (same helpers as `runAiBot`).
2. Reuses **`apply_filters`**, **`check_blacklist`**, **`get_page_info`**, **`login_LN`** from **`runAiBot.py`**.
3. Extracts hiring contact + “people you can reach out to” when present; writes **`all excels/ai_hr_info_list.xlsx`**.
4. Never submits an application.

**Run**

```bash
cd Auto_job_applier_linkedIn
python hrAiBot.py
```

**Tune speed:** `hr_ai_bot_click_gap` in `config/settings.py`.

---

## Troubleshooting

| Issue | What to try |
|--------|----------------|
| Chrome / driver errors | Set **`safe_mode = True`** in `config/settings.py`; update Chrome; toggle **`stealth_mode`**. |
| `hrAiBot` import errors | Run commands from the **`Auto_job_applier_linkedIn`** directory so `python hrAiBot.py` sees `runAiBot.py` on the path. |
| Forms fail or LinkedIn flags automation | Increase **`click_gap`**, **`application_gap`**, and Easy Apply **`easy_apply_*_duration_sec`** in `config/settings.py`; avoid running for long uninterrupted sessions. |

---

## File map (high level)

- **`runAiBot.py`** — LinkedIn login, filters, job loop, Easy Apply / external flow, CSV logging, optional AI.
- **`hrAiBot.py`** — Same login + filters + pagination; Excel-only HR/outreach export; **no** submits.
- **`config/`** — All knobs you edit for credentials, search, and behavior.
- **`modules/`** — Chrome session, clicks, validators, AI connectors, HR Excel helpers.
- **`requirements.txt`** — Pip dependencies; install with **`pip install -r requirements.txt`**.

---

## Optional: web UI for CSVs

**`app.py`** — small Flask app to browse applied-jobs CSVs under `all excels/`. Run separately; install deps are already included when you use `requirements.txt`.

---

## Notes

- Respect LinkedIn’s terms of service and use conservative delays.
- API keys and passwords belong in **`config/secrets.py`** (keep that file private); this project does not require custom shell environment variables for those.
