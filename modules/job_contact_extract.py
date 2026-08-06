"""
Extract hiring-team / HR and "People you can reach out to" contacts from the
current LinkedIn job details pane. extract_hr_from_current_job_page is shared with
runAiBot; extract_outreach_people is used by hrAiBot only.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse, urlunparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from modules.clickers_and_finders import scroll_to_view
from modules.helpers import buffer
from modules import hr_sdui

# "People you can reach out to" → Show all → modal list; artdeco pagination is usually 10 pages max.
MAX_OUTREACH_MODAL_PAGES = 10


def normalize_profile_url(href: str | None) -> str:
    if not href:
        return ""
    href = href.strip()
    if "/in/" not in href:
        return href
    parsed = urlparse(href)
    path = parsed.path.split("?", 1)[0].rstrip("/")
    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))


def extract_hr_from_current_job_page(driver: WebDriver, wait_seconds: float = 2) -> tuple[str, str]:
    """
    Same source as runAiBot hiring block: hirer card on the job view.
    Returns (hr_name, hr_link); "Unknown" when not found.

    Tries the new SDUI detail pane first, then the legacy hirer card.
    """
    try:
        sdui_name, sdui_link = hr_sdui.extract_hr(driver, wait_seconds=wait_seconds)
        if sdui_link and sdui_link != "Unknown":
            return sdui_name, sdui_link
    except Exception:
        pass

    hr_name = "Unknown"
    hr_link = "Unknown"
    try:
        hr_info_card = WebDriverWait(driver, wait_seconds).until(
            EC.presence_of_element_located((By.CLASS_NAME, "hirer-card__hirer-information"))
        )
        hr_link_el = hr_info_card.find_element(By.TAG_NAME, "a")
        href = hr_link_el.get_attribute("href")
        hr_link = normalize_profile_url(href) if href else "Unknown"
        try:
            hr_name = hr_info_card.find_element(By.TAG_NAME, "span").text.strip() or "Unknown"
        except Exception:
            hr_name = "Unknown"
    except Exception:
        pass
    return hr_name, hr_link


def scroll_job_details_pane_for_outreach(driver: WebDriver, gap: float) -> None:
    """
    "People you can reach out to" is below the hirer card; scroll the job detail column
    so LinkedIn mounts the section and profile hrefs.
    """
    g = max(0.0, float(gap))
    step_sleep = min(max(0.08, g * 0.45), 0.3)
    after_chunk = max(0.18, g * 0.65)
    fallback_sleep = max(0.15, g * 0.55)
    selectors = (
        "div.jobs-details__main-content",
        "div.jobs-details",
        "div.scaffold-layout__detail",
        "div.job-view-layout",
    )
    for css in selectors:
        try:
            el = driver.find_element(By.CSS_SELECTOR, css)
            for _ in range(8):
                driver.execute_script(
                    "arguments[0].scrollTop = arguments[0].scrollTop + 500;",
                    el,
                )
                buffer(step_sleep)
            driver.execute_script(
                "arguments[0].scrollTop = arguments[0].scrollHeight;",
                el,
            )
            buffer(after_chunk)
            return
        except Exception:
            continue
    try:
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        buffer(fallback_sleep)
    except Exception:
        pass


def js_collect_profile_links(driver: WebDriver, root) -> list[tuple[str, str]]:
    """
    Read all /in/ profile anchors inside root (handles lazy hrefs better than Selenium alone).
    """
    script = """
    var root = arguments[0];
    if (!root) return [];
    var out = [];
    var seen = {};
    var nodes = root.querySelectorAll('a[href*="/in/"]');
    for (var i = 0; i < nodes.length; i++) {
      var a = nodes[i];
      var href = (a.href || a.getAttribute('href') || '').trim();
      if (!href || href.indexOf('/in/') < 0) continue;
      if (href.indexOf('/in/company') !== -1) continue;
      var path = href.split('?')[0].split('#')[0];
      if (!path || seen[path]) continue;
      seen[path] = true;
      var name = (a.innerText || a.textContent || '').trim().split('\\n')[0].trim();
      if (!name || name.length < 2) name = path;
      out.push([name, path]);
    }
    return out;
    """
    try:
        raw = driver.execute_script(script, root)
        if not raw:
            return []
        pairs: list[tuple[str, str]] = []
        for row in raw:
            if not row or len(row) < 2:
                continue
            pairs.append((str(row[0]).strip(), normalize_profile_url(str(row[1]))))
        return pairs
    except Exception:
        return []


def merge_pairs_into(out: list[tuple[str, str]], seen: set[str], pairs: list[tuple[str, str]]) -> None:
    for name, url in pairs:
        if not url or "/in/" not in url:
            continue
        if re.search(r"/in/company\b", url):
            continue
        clean = normalize_profile_url(url)
        if not clean or clean in seen:
            continue
        seen.add(clean)
        nm = (name or "").strip() or clean
        out.append((nm, clean))


def append_profile_anchors(root, out: list[tuple[str, str]], seen: set[str]) -> None:
    for a in root.find_elements(
        By.XPATH,
        (
            ".//a[contains(@href, '/in/')]"
            " | .//a[contains(@class, 'optional-action-target') and contains(@href, '/in/')]"
        ),
    ):
        href = a.get_attribute("href") or ""
        if "/in/" not in href:
            continue
        if re.search(r"/in/company\b", href):
            continue
        clean = normalize_profile_url(href)
        if not clean or clean in seen:
            continue
        seen.add(clean)
        name = (a.text or "").strip()
        if not name:
            try:
                for sp in a.find_elements(By.TAG_NAME, "span"):
                    t = (sp.text or "").strip()
                    if t and len(t) > 1:
                        name = t
                        break
            except Exception:
                pass
        if not name:
            name = clean
        out.append((name, clean))


_REACH_OUT_HEADING_XPATH = (
    "//h2[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
    "'people you can reach out to')]"
    " | //h3[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
    "'people you can reach out to')]"
)
_REACH_OUT_TEXT_XPATH = (
    "//*[self::h2 or self::h3 or self::p]"
    "[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
    "'people you can reach out to')]"
)


def find_reach_out_section(driver: WebDriver):
    for xp in (
        _REACH_OUT_HEADING_XPATH,
        _REACH_OUT_TEXT_XPATH,
    ):
        for h in driver.find_elements(By.XPATH, xp):
            for anc in (
                "./ancestor::section[1]",
                "./ancestor::div[contains(@class,'jobs-details')][1]",
            ):
                try:
                    return h.find_element(By.XPATH, anc)
                except Exception:
                    continue
    return None


def click_show_all_near_reach_heading(driver: WebDriver, gap: float) -> bool:
    try:
        h = driver.find_element(
            By.XPATH,
            f"{_REACH_OUT_HEADING_XPATH} | {_REACH_OUT_TEXT_XPATH}",
        )
        for xp in (
            "./ancestor::section[1]//button[contains(normalize-space(.), 'Show all')]",
            "./ancestor::section[1]//a[contains(normalize-space(.), 'Show all')]",
            "./following::button[contains(normalize-space(.), 'Show all')][1]",
            "./following::a[contains(normalize-space(.), 'Show all')][1]",
        ):
            try:
                el = h.find_element(By.XPATH, xp)
                scroll_to_view(driver, el)
                buffer(gap)
                el.click()
                buffer(gap)
                return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def click_show_all_in_section(driver: WebDriver, section, gap: float) -> bool:
    xps = (
        ".//button[.//span[normalize-space()='Show all']]",
        ".//a[.//span[normalize-space()='Show all']]",
        ".//span[normalize-space()='Show all']/ancestor::button[1]",
        ".//button[contains(normalize-space(.), 'Show all')]",
        ".//a[contains(normalize-space(.), 'Show all')]",
    )
    for xp in xps:
        try:
            el = section.find_element(By.XPATH, xp)
            scroll_to_view(driver, el)
            buffer(gap)
            el.click()
            buffer(gap)
            return True
        except Exception:
            continue
    for xp in (
        ".//following::button[contains(normalize-space(.), 'Show all')][1]",
        ".//following::a[contains(normalize-space(.), 'Show all')][1]",
    ):
        try:
            el = section.find_element(By.XPATH, xp)
            scroll_to_view(driver, el)
            buffer(gap)
            el.click()
            buffer(gap)
            return True
        except Exception:
            continue
    return False


def alumni_overlay_root_from_heading(heading) -> object | None:
    for xp in (
        "./ancestor::div[@role='dialog'][1]",
        "./ancestor::div[contains(@class,'artdeco-modal')][1]",
        "./ancestor::aside[1]",
    ):
        try:
            return heading.find_element(By.XPATH, xp)
        except Exception:
            continue
    return None


def wait_alumni_list_overlay(driver: WebDriver, timeout: float = 16):
    """
    "In your network" alumni list often lives in artdeco-modal without a reliable role=dialog.
    Prefer heading match, then ancestor modal; fall back to any dialog with profile links.
    """
    try:
        h = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located(
                (
                    By.XPATH,
                    "//*[self::h2 or self::h3][contains(translate(normalize-space(.), "
                    "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'in your network')]",
                )
            )
        )
        root = alumni_overlay_root_from_heading(h)
        if root is not None:
            return root
    except Exception:
        pass
    try:
        link = WebDriverWait(driver, max(timeout - 2, 4)).until(
            EC.presence_of_element_located(
                (
                    By.XPATH,
                    (
                        "//div[contains(@class,'artdeco-modal')]//a[contains(@href,'/in/') "
                        "and not(contains(@href,'/in/company'))]"
                    ),
                )
            )
        )
        for xp in (
            "./ancestor::div[contains(@class,'artdeco-modal')][1]",
            "./ancestor::div[@role='dialog'][1]",
        ):
            try:
                return link.find_element(By.XPATH, xp)
            except Exception:
                continue
    except Exception:
        pass
    try:
        link = WebDriverWait(driver, 4).until(
            EC.presence_of_element_located(
                (
                    By.XPATH,
                    "//div[@role='dialog']//a[contains(@href,'/in/') and not(contains(@href,'/in/company'))]",
                )
            )
        )
        return link.find_element(By.XPATH, "./ancestor::div[@role='dialog'][1]")
    except Exception:
        return None


def refind_visible_alumni_overlay(driver: WebDriver):
    for xp in (
        "//div[contains(@class,'artdeco-modal') and contains(@class,'artdeco-modal--layer-default')]",
        "//div[contains(@class,'artdeco-modal')]",
        "//div[@role='dialog']",
    ):
        for el in reversed(driver.find_elements(By.XPATH, xp)):
            try:
                if not el.is_displayed():
                    continue
                t = (el.text or "").lower()
                if "in your network" in t or "school alumni" in t or "alumni who work" in t:
                    return el
            except Exception:
                continue
    return None


def close_top_dialog(driver: WebDriver, gap: float) -> None:
    dismiss_xps = (
        "//div[contains(@class,'artdeco-modal')]//button[contains(@class,'artdeco-modal__dismiss')]",
        "//div[@role='dialog']//button[contains(@aria-label, 'Dismiss')]",
        "//div[@role='dialog']//button[contains(@aria-label, 'Close')]",
        "//button[contains(@class, 'artdeco-modal__dismiss')]",
    )
    for xp in dismiss_xps:
        try:
            btn = driver.find_element(By.XPATH, xp)
            if btn.is_displayed():
                btn.click()
                buffer(gap)
                return
        except Exception:
            continue
    try:
        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        buffer(gap)
    except Exception:
        pass


def click_overlay_pagination(driver: WebDriver, page_num: int, gap: float) -> bool:
    roots = (
        "//div[contains(@class,'artdeco-modal') and contains(@class,'artdeco-modal--layer-default')]",
        "//div[@role='dialog']",
    )
    for root in roots:
        xps = (
            f"{root}//button[@aria-label='Page {page_num}']",
            f"{root}//button[contains(@aria-label, 'Page {page_num}')]",
            f"{root}//li[contains(@class,'artdeco-pagination')]//button[normalize-space()='{page_num}']",
        )
        for xp in xps:
            try:
                btn = driver.find_element(By.XPATH, xp)
                if not btn.is_displayed():
                    continue
                scroll_to_view(driver, btn)
                btn.click()
                buffer(max(0.15, float(gap) * 0.7))
                return True
            except Exception:
                continue
    return False


def click_dialog_next(driver: WebDriver, gap: float) -> bool:
    for xp in (
        "//div[contains(@class,'artdeco-modal') and contains(@class,'artdeco-modal--layer-default')]//button[@aria-label='Next']",
        "//div[contains(@class,'artdeco-modal') and contains(@class,'artdeco-modal--layer-default')]//button[contains(@aria-label, 'Next')]",
        "//div[@role='dialog']//button[@aria-label='Next']",
        "//div[@role='dialog']//button[contains(@aria-label, 'Next')]",
    ):
        try:
            btn = driver.find_element(By.XPATH, xp)
            if not btn.is_displayed():
                continue
            if (btn.get_attribute("aria-disabled") or "").lower() == "true":
                return False
            if "disabled" in (btn.get_attribute("class") or ""):
                return False
            scroll_to_view(driver, btn)
            btn.click()
            buffer(max(0.15, float(gap) * 0.7))
            return True
        except Exception:
            continue
    return False


def collect_from_overlay_once(driver: WebDriver, root, out: list[tuple[str, str]], seen: set[str]) -> None:
    append_profile_anchors(root, out, seen)
    merge_pairs_into(out, seen, js_collect_profile_links(driver, root))


def extract_outreach_people(
    driver: WebDriver,
    click_gap: float = 1,
    hr_link: str = "",
    job_id: str = "",
) -> tuple[list[tuple[str, str]], bool]:
    """
    "People you can reach out to" — scrolls job details, opens Show all, scrapes the
    alumni modal (Selenium + JS), paginates up to MAX_OUTREACH_MODAL_PAGES.

    Returns (alumni_rows, had_reach_out_section). When had_reach_out_section is False,
    callers should treat alumni as absent (e.g. write "null" in Excel).

    On SDUI pages, opens "Show all" in the reach-out slot and excludes the HR profile.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    gap = max(0.0, float(click_gap))
    modal_pause = max(0.22, gap * 1.0)
    had_section = False

    try:
        jid = job_id or hr_sdui.current_job_id(driver)
        if hr_sdui.people_slot(driver, jid):
            return hr_sdui.extract_alumni(driver, job_id=jid, hr_link=hr_link, click_gap=gap)
    except Exception:
        pass

    try:
        scroll_job_details_pane_for_outreach(driver, gap)
        try:
            WebDriverWait(driver, 14).until(
                EC.presence_of_element_located(
                    (By.XPATH, f"{_REACH_OUT_HEADING_XPATH} | {_REACH_OUT_TEXT_XPATH}")
                )
            )
        except Exception:
            pass
        section = find_reach_out_section(driver)
        if section is None:
            return out, False
        had_section = True
        try:
            scroll_to_view(driver, section)
            buffer(modal_pause)
        except Exception:
            pass

        modal_opened = click_show_all_in_section(driver, section, gap)
        if not modal_opened:
            modal_opened = click_show_all_near_reach_heading(driver, gap)
        if modal_opened:
            overlay = wait_alumni_list_overlay(driver, timeout=22)
            if overlay is not None:
                try:
                    buffer(modal_pause)
                    for page_idx in range(1, MAX_OUTREACH_MODAL_PAGES + 1):
                        root = refind_visible_alumni_overlay(driver)
                        if root is None:
                            root = overlay
                        try:
                            if not root.is_displayed():
                                root = refind_visible_alumni_overlay(driver) or root
                        except Exception:
                            root = refind_visible_alumni_overlay(driver)
                            if root is None:
                                break
                        collect_from_overlay_once(driver, root, out, seen)
                        if page_idx >= MAX_OUTREACH_MODAL_PAGES:
                            break
                        advanced = click_overlay_pagination(driver, page_idx + 1, gap)
                        if not advanced:
                            advanced = click_dialog_next(driver, gap)
                        if not advanced:
                            break
                finally:
                    close_top_dialog(driver, gap)
                return out, had_section
            close_top_dialog(driver, gap)

        append_profile_anchors(section, out, seen)
        merge_pairs_into(out, seen, js_collect_profile_links(driver, section))
    except Exception:
        pass
    return out, had_section
