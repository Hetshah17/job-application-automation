'''
hrAiBot — scrape hiring + “People you can reach out to” from LinkedIn job search
without applying. Uses the same search URL + All filters pipeline as runAiBot.

runAiBot.py handles Easy Apply pacing for applies only; shared behavior is imported read-only (apply_filters,
pagination, blacklist) or duplicated in modules/hr_job_listing.py where behavior
must differ (e.g. do not skip Applied cards).

Run from Auto_job_applier_linkedIn:
    python hrAiBot.py
'''

from __future__ import annotations

import os
import sys
import pyautogui
from random import shuffle
from urllib.parse import quote

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    NoSuchElementException,
    NoSuchWindowException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)

from config.search import randomize_search_order, search_terms, switch_number
from config.settings import hr_ai_bot_click_gap, keep_screen_awake

from modules.clickers_and_finders import scroll_to_view
from modules.helpers import buffer, print_lg
from modules.hr_info_excel import append_hr_info_row
from modules.hr_job_listing import get_hr_job_main_details
from modules.job_contact_extract import extract_hr_from_current_job_page, extract_outreach_people
from modules.open_chrome import driver, wait
from modules.validator import validate_config

# Read-only reuse of the production search + filter + pagination helpers.
from runAiBot import (  # noqa: E402
    apply_filters,
    check_blacklist,
    get_page_info,
    is_logged_in_LN,
    login_LN,
)

_ROOT = os.path.dirname(os.path.abspath(__file__))
HR_EXCEL_PATH = os.path.join(_ROOT, "all excels", "ai_hr_info_list.xlsx")


def _hr_pause(base: float, floor: float = 0.12) -> float:
    '''Scale fixed sleeps by hr_ai_bot_click_gap (faster when gap is low).'''
    g = float(hr_ai_bot_click_gap)
    return max(floor, base * max(0.25, g))


def scrape_hr_outreach() -> None:
    rejected_jobs: set[str] = set()
    blacklisted_companies: set[str] = set()
    terms = list(search_terms)
    if randomize_search_order:
        shuffle(terms)

    for search_term in terms:
        driver.get(f"https://www.linkedin.com/jobs/search/?keywords={quote(search_term)}")
        print_lg("\n________________________________________________________________________________________________________________________\n")
        print_lg(f'\n>>>> [hrAiBot] Searching "{search_term}" <<<<\n\n')

        buffer(_hr_pause(1.0, 0.45))
        apply_filters()

        current_count = 0
        try:
            while current_count < switch_number:
                try:
                    wait.until(EC.presence_of_all_elements_located((By.XPATH, "//li[@data-occludable-job-id]")))
                except TimeoutException as te:
                    print_lg("[hrAiBot] Timed out waiting for job list; stopping this search term.", te)
                    break

                buffer(_hr_pause(1.35, 0.55))
                job_listings = driver.find_elements(By.XPATH, "//li[@data-occludable-job-id]")

                for job in job_listings:
                    if keep_screen_awake:
                        pyautogui.press("shiftright")
                    if current_count >= switch_number:
                        break
                    print_lg("\n-@-\n")

                    try:
                        job_id, title, company, _work_location, _work_style, skip = get_hr_job_main_details(
                            job,
                            blacklisted_companies,
                            rejected_jobs,
                            post_click_pause=float(hr_ai_bot_click_gap),
                        )
                        if skip:
                            continue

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
                            hr_name = company
                        if hr_link == "Unknown" or not str(hr_link).strip():
                            hr_link = company

                        buffer(_hr_pause(0.45, 0.18))
                        alumni, had_reach_out = extract_outreach_people(driver, float(hr_ai_bot_click_gap))
                        n_profiles = len(alumni)
                        if not had_reach_out:
                            alumni = [("null", "null")]
                        append_hr_info_row(HR_EXCEL_PATH, title, company, hr_name, hr_link, alumni)
                        print_lg(
                            f'[hrAiBot] Appended Excel row: "{title}" | {company} | ID {job_id} | '
                            f"profiles={n_profiles} reach_out_section={'yes' if had_reach_out else 'no (excel: null)'}"
                        )
                        current_count += 1
                    except Exception as e:
                        print_lg(f"[hrAiBot] Error on one job, continuing. {e!s}")

                if current_count >= switch_number:
                    break

                clicked_next = False
                for _attempt in range(4):
                    try:
                        pagination_element, current_page = get_page_info()
                        if pagination_element is None or current_page is None:
                            print_lg("Couldn't find pagination element, probably at the end page of results!")
                            break
                        next_btn = pagination_element.find_element(
                            By.XPATH, f".//button[@aria-label='Page {current_page + 1}']"
                        )
                        scroll_to_view(driver, next_btn)
                        next_btn.click()
                        buffer(_hr_pause(0.95, 0.45))
                        print_lg(f"\n>-> Now on Page {current_page + 1} \n")
                        clicked_next = True
                        break
                    except StaleElementReferenceException:
                        buffer(_hr_pause(0.35, 0.15))
                        continue
                    except NoSuchElementException:
                        print_lg(
                            f"\n>-> Didn't find next results page after page {current_page if current_page is not None else '?'}. End of results.\n"
                        )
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
