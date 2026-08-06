"""
HR scrape only: same job-card navigation as runAiBot.get_job_main_details but does not skip
jobs with an "Applied" footer (so outreach data can be collected for those listings).

runAiBot.py is intentionally not modified to depend on this module.
"""

from __future__ import annotations

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement

from config.settings import click_gap
from modules.clickers_and_finders import scroll_to_view, wait_span_click
from modules.helpers import buffer, print_lg
from modules.hr_sdui import card_job_id, click_card, is_sdui_card, parse_card_text
from modules.open_chrome import actions, driver


def hr_discard_stuck_modal() -> None:
    actions.send_keys(Keys.ESCAPE).perform()
    wait_span_click(driver, "Discard", 2)


def get_sdui_job_main_details(
    job: WebElement,
    blacklisted_companies: set,
    rejected_jobs: set,
    post_click_pause: float | None = None,
) -> tuple[str, str, str, str, str, bool]:
    """New-SDUI job card: parse text + click the role="button" card to load its detail pane."""
    job_id = card_job_id(job)
    title, company, work_location, work_style = parse_card_text(job)

    skip = False
    if company in blacklisted_companies:
        print_lg(f'Skipping "{title} | {company}" job (Blacklisted Company). Job ID: {job_id}!')
        skip = True
    elif job_id in rejected_jobs:
        print_lg(f'Skipping previously rejected "{title} | {company}" job. Job ID: {job_id}!')
        skip = True

    if not skip:
        pause = post_click_pause if post_click_pause is not None else click_gap
        click_card(driver, job, job_id, pause=float(pause))
    return (job_id, title, company, work_location, work_style, skip)


def get_hr_job_main_details(
    job: WebElement,
    blacklisted_companies: set,
    rejected_jobs: set,
    post_click_pause: float | None = None,
) -> tuple[str, str, str, str, str, bool]:
    """
    Mirrors runAiBot.get_job_main_details; omits the job-card "Applied" state skip.
    `post_click_pause` overrides config `click_gap` after opening the job card (hrAiBot uses this for speed).

    Handles both the new SDUI job cards and the legacy occludable markup.
    """
    if is_sdui_card(job):
        return get_sdui_job_main_details(job, blacklisted_companies, rejected_jobs, post_click_pause)

    skip = False
    job_details_button = job.find_element(By.TAG_NAME, "a")
    scroll_to_view(driver, job_details_button, True)
    job_id = job.get_dom_attribute("data-occludable-job-id")
    title = job_details_button.text
    title = title[: title.find("\n")]
    other_details = job.find_element(By.CLASS_NAME, "artdeco-entity-lockup__subtitle").text
    index = other_details.find(" · ")
    company = other_details[:index]
    work_location = other_details[index + 3 :]
    work_style = work_location[work_location.rfind("(") + 1 : work_location.rfind(")")]
    work_location = work_location[: work_location.rfind("(")].strip()

    if company in blacklisted_companies:
        print_lg(f'Skipping "{title} | {company}" job (Blacklisted Company). Job ID: {job_id}!')
        skip = True
    elif job_id in rejected_jobs:
        print_lg(f'Skipping previously rejected "{title} | {company}" job. Job ID: {job_id}!')
        skip = True

    try:
        if not skip:
            job_details_button.click()
    except Exception:
        print_lg(f'Failed to click "{title} | {company}" job on details button. Job ID: {job_id}!')
        hr_discard_stuck_modal()
        job_details_button.click()
    buffer(post_click_pause if post_click_pause is not None else click_gap)
    return (job_id, title, company, work_location, work_style, skip)
