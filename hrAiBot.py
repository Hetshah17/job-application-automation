"""
hrAiBot — scrape hiring + “People you can reach out to” from LinkedIn job search
without applying. Uses the same search URL + All filters pipeline as runAiBot.

runAiBot.py handles Easy Apply pacing for applies only; shared behavior is imported read-only (apply_filters,
pagination, blacklist) or duplicated in modules/hr_job_listing.py where behavior
must differ (e.g. do not skip Applied cards).

Run from Auto_job_applier_linkedIn:
    python hrAiBot.py
"""

from __future__ import annotations

import os
import sys
import time
import pyautogui
from random import shuffle

from selenium.webdriver.common.by import By
from selenium.common.exceptions import (
    NoSuchElementException,
    NoSuchWindowException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)

from config.search import about_company_bad_words, randomize_search_order, search_terms, switch_number
from config.settings import hr_ai_bot_click_gap, keep_screen_awake

from modules.helpers import buffer, print_lg
from modules.hr_info_excel import append_hr_info_row
from modules.hr_job_listing import get_hr_job_main_details
from modules.hr_sdui import dedupe_job_cards, is_sdui_card
from modules.job_contact_extract import extract_hr_from_current_job_page, extract_outreach_people
from modules.open_chrome import driver
from modules.validator import validate_config

# Read-only reuse of the production search + filter + pagination helpers.
from runAiBot import (  # noqa: E402
    check_blacklist,
    go_to_next_jobs_page,
    is_logged_in_LN,
    login_LN,
    navigate_to_job_search,
)

_ROOT = os.path.dirname(os.path.abspath(__file__))
HR_EXCEL_PATH = os.path.join(_ROOT, "all excels", "ai_hr_info_list.xlsx")


def hr_pause(base: float, floor: float = 0.12) -> float:
    """Scale fixed sleeps by hr_ai_bot_click_gap (faster when gap is low)."""
    g = float(hr_ai_bot_click_gap)
    return max(floor, base * max(0.25, g))


# Candidate selectors for a single job card in the results list. LinkedIn markup varies
# between the classic /jobs/search/ panel and the newer /jobs/search-results/ page, so we
# try each in order and use the first that matches. The first entry is the legacy default.
_JOB_CARD_XPATH_CANDIDATES = (
    "//div[starts-with(@componentkey,'job-card-component-ref-') and @role='button']",
    "//div[starts-with(@componentkey,'job-card-component-ref-')]",
    "//li[@data-occludable-job-id]",
    "//div[@data-job-id]",
    "//li[.//div[@data-job-id]]",
    "//div[contains(@class,'job-card-job-posting-card-wrapper')]",
    "//li[contains(@class,'scaffold-layout__list-item')]",
    "//div[contains(@class,'job-card-container')]",
    "//ul[contains(@class,'scaffold-layout__list-container')]/li",
    "//li[contains(@class,'jobs-search-results__list-item')]",
)

# Kept for the loop's re-find step; updated to whichever candidate actually matched.
_JOB_CARD_XPATH = _JOB_CARD_XPATH_CANDIDATES[0]

# Signals that we're on LinkedIn's logged-out / public / guest jobs layout instead
# of the authenticated search panel. The scraper cannot parse these cards.
_GUEST_LAYOUT_XPATHS = (
    "//div[contains(@class,'base-search-card')]",
    "//ul[contains(@class,'jobs-search__results-list')]",
    "//a[contains(@href,'/authwall')]",
    "//button[normalize-space()='Sign in']",
    "//a[normalize-space()='Join now']",
)


def dump_debug_page() -> str | None:
    """Save the current page HTML so the exact job-card markup can be inspected offline."""
    try:
        out_dir = os.path.join(_ROOT, "logs")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "hr_debug_page.html")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(driver.page_source)
        return out_path
    except Exception as e:
        print_lg(f"[hrAiBot] Could not save debug page HTML: {e!s}")
        return None


def diagnose_missing_job_list() -> None:
    """Explain (instead of silently exiting) why the authenticated job list never appeared."""
    try:
        current_url = driver.current_url
    except Exception:
        current_url = "<unavailable>"

    print_lg(f"[hrAiBot] No job cards found. Current URL: {current_url}")

    # Report how many elements each candidate selector matches, to pinpoint the real markup.
    print_lg("[hrAiBot] Job-card selector probe (matches per candidate):")
    for xp in _JOB_CARD_XPATH_CANDIDATES:
        try:
            n = len(driver.find_elements(By.XPATH, xp))
        except Exception:
            n = -1
        print_lg(f"    {n:>4}  {xp}")

    on_guest_layout = False
    for xp in _GUEST_LAYOUT_XPATHS:
        try:
            if driver.find_elements(By.XPATH, xp):
                on_guest_layout = True
                break
        except Exception:
            continue

    dump_path = dump_debug_page()
    if dump_path:
        print_lg(f"[hrAiBot] Saved page HTML for inspection: {dump_path}")

    if "authwall" in current_url or "/login" in current_url or on_guest_layout:
        print_lg(
            "[hrAiBot] You appear to be signed OUT of LinkedIn (guest/public results layout). "
            "The scraper needs the logged-in search panel. Fixes:\n"
            "  1) Set safe_mode = False in config/settings.py so it uses your real Chrome profile, OR\n"
            "  2) Sign in manually in the opened browser before pressing 'Look's good, Continue'."
        )
    else:
        print_lg(
            "[hrAiBot] The job list didn't render, or LinkedIn's markup changed. See the selector "
            "probe above and the saved HTML to update the card selector."
        )


def wait_for_job_cards(timeout: float = 25.0, poll: float = 0.8) -> list:
    """
    Wait for job cards, trying each candidate selector and nudging the lazy list to render.

    On success, sets the module-level `_JOB_CARD_XPATH` to the selector that matched so the
    caller's re-find uses the same one. Returns the card elements (empty if none appeared).
    """
    global _JOB_CARD_XPATH
    deadline = time.time() + max(1.0, timeout)
    scroll_fraction = 0.0
    while time.time() < deadline:
        for xp in _JOB_CARD_XPATH_CANDIDATES:
            try:
                cards = driver.find_elements(By.XPATH, xp)
            except Exception:
                cards = []
            if cards:
                cards = dedupe_job_cards(cards)
                if xp != _JOB_CARD_XPATH:
                    print_lg(f"[hrAiBot] Matched job cards with selector: {xp}")
                _JOB_CARD_XPATH = xp
                return cards

        # Nudge lazy loading: scroll the results panel (and window) so more items render.
        try:
            scroll_fraction = min(1.0, scroll_fraction + 0.25)
            driver.execute_script(
                "window.scrollTo(0, document.body.scrollHeight * arguments[0]);"
                "var p=document.querySelector('.scaffold-layout__list, .jobs-search-results-list');"
                "if(p){p.scrollTop = p.scrollHeight * arguments[0];}",
                scroll_fraction,
            )
        except Exception:
            pass
        buffer(poll)
    return []


def scrape_hr_outreach() -> None:
    rejected_jobs: set[str] = set()
    blacklisted_companies: set[str] = set()
    processed_job_ids: set[str] = set()
    terms = list(search_terms)
    if randomize_search_order:
        shuffle(terms)

    for search_term in terms:
        navigate_to_job_search(search_term)
        buffer(hr_pause(1.0, 0.45))

        current_count = 0
        try:
            while current_count < switch_number:
                job_listings = wait_for_job_cards(timeout=25.0, poll=hr_pause(0.8, 0.5))
                if not job_listings:
                    diagnose_missing_job_list()
                    print_lg("[hrAiBot] Stopping this search term.")
                    break

                buffer(hr_pause(1.35, 0.55))
                job_listings = dedupe_job_cards(driver.find_elements(By.XPATH, _JOB_CARD_XPATH))

                for job in job_listings:
                    if keep_screen_awake:
                        pyautogui.press("shiftright")
                    if current_count >= switch_number:
                        break
                    print_lg("\n-@-\n")

                    try:
                        sdui = is_sdui_card(job)
                        job_id, title, company, _work_location, _work_style, skip = get_hr_job_main_details(
                            job,
                            blacklisted_companies,
                            rejected_jobs,
                            post_click_pause=float(hr_ai_bot_click_gap),
                        )
                        if skip:
                            continue
                        if job_id and job_id in processed_job_ids:
                            continue

                        if sdui:
                            # New SDUI has no legacy "About Company" box; blacklist by company name.
                            bad = next(
                                (w for w in about_company_bad_words if w.lower() in (company or "").lower()),
                                None,
                            )
                            if bad:
                                rejected_jobs.add(job_id)
                                blacklisted_companies.add(company)
                                print_lg(f'Company "{company}" contains "{bad}". Skipping this job!\n')
                                continue
                        else:
                            try:
                                rejected_jobs, blacklisted_companies, _jobs_top_card = check_blacklist(
                                    rejected_jobs, job_id, company, blacklisted_companies
                                )
                            except ValueError as e:
                                print_lg(e, "Skipping this job!\n")
                                continue
                            except Exception:
                                print_lg("Failed to scroll to About Company!")
                                continue

                        hr_wait = max(0.7, float(hr_ai_bot_click_gap) * 1.75)
                        hr_name, hr_link = extract_hr_from_current_job_page(driver, wait_seconds=hr_wait)
                        if hr_name == "Unknown" or not str(hr_name).strip():
                            hr_name = ""
                        if hr_link == "Unknown" or not str(hr_link).strip():
                            hr_link = ""

                        buffer(hr_pause(0.45, 0.18))
                        alumni, had_reach_out = extract_outreach_people(
                            driver,
                            float(hr_ai_bot_click_gap),
                            hr_link=hr_link,
                            job_id=job_id,
                        )
                        n_profiles = len(alumni)
                        if not had_reach_out or not alumni:
                            alumni = [("null", "null")]
                        append_hr_info_row(HR_EXCEL_PATH, title, company, hr_name, hr_link, alumni)
                        print_lg(
                            f'[hrAiBot] Appended Excel row: "{title}" | {company} | ID {job_id} | '
                            f"profiles={n_profiles} reach_out_section={'yes' if had_reach_out else 'no (excel: null)'}"
                        )
                        processed_job_ids.add(job_id)
                        current_count += 1
                    except Exception as e:
                        print_lg(f"[hrAiBot] Error on one job, continuing. {e!s}")

                if current_count >= switch_number:
                    break

                clicked_next = False
                for _attempt in range(4):
                    try:
                        if go_to_next_jobs_page(None):
                            clicked_next = True
                            break
                        print_lg("Couldn't find pagination element, probably at the end page of results!")
                        break
                    except StaleElementReferenceException:
                        buffer(hr_pause(0.35, 0.15))
                        continue
                    except NoSuchElementException:
                        print_lg("\n>-> Didn't find next results page. End of results.\n")
                        break
                if not clicked_next:
                    break

        except NoSuchWindowException as e:
            print_lg("Browser window closed or session invalid.", e)
            raise
        except WebDriverException as e:
            if isinstance(e, TimeoutException):
                print_lg("[hrAiBot] WebDriver timeout; stopping this search term.", e)
            else:
                print_lg("[hrAiBot] WebDriver error; stopping this search term.", e)


def main() -> None:
    print_lg("[hrAiBot] Starting (scrape-only, no applications).")
    try:
        validate_config()
    except Exception as e:
        print_lg("[hrAiBot] validate_config failed:", e)
        sys.exit(1)

    driver.get("https://www.linkedin.com/login")
    if not is_logged_in_LN():
        login_LN()

    try:
        scrape_hr_outreach()
    finally:
        print_lg(f"[hrAiBot] Output: {HR_EXCEL_PATH}")
        try:
            if driver:
                driver.quit()
        except WebDriverException:
            pass
        except Exception as e:
            print_lg("[hrAiBot] driver.quit()", e)


if __name__ == "__main__":
    main()
