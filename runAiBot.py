"""LinkedIn job apply runner — local project."""

# Imports
import os
import csv
import re
import time
import pyautogui

# Set CSV field size limit to prevent field size errors
csv.field_size_limit(1000000)  # Set to 1MB instead of default 131KB

from random import choice, shuffle, randint, uniform
from datetime import datetime

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support.select import Select
from selenium.webdriver.remote.webelement import WebElement
from selenium.common.exceptions import (
    NoSuchElementException,
    NoSuchWindowException,
    ElementNotInteractableException,
    WebDriverException,
    TimeoutException,
    StaleElementReferenceException,
)

from config.personals import *
from config.questions import *
from config.search import *
from config.secrets import use_AI, username, password, ai_provider
from config.settings import *

from modules.open_chrome import *
from modules.helpers import *
from modules.clickers_and_finders import *
from modules.validator import validate_config
from modules.linkedin_search_url import build_jobs_search_url, warn_if_ui_only_filters
from modules.easy_apply_flow import (
    find_easy_apply_modal,
    refresh_easy_apply_modal,
    looks_like_easy_apply_root,
    close_easy_apply_overlay,
    diagnose as _diagnose_easy_apply,
)
from modules.hr_sdui import (
    card_job_id,
    click_card,
    current_job_id,
    dedupe_job_cards,
    is_sdui_card,
    parse_card_text,
)
from modules.job_contact_extract import extract_hr_from_current_job_page

if use_AI:
    from modules.ai.openaiConnections import (
        ai_create_openai_client,
        ai_extract_skills,
        ai_answer_question,
        ai_close_openai_client,
    )
    from modules.ai.deepseekConnections import (
        deepseek_create_client,
        deepseek_extract_skills,
        deepseek_answer_question,
    )
    from modules.ai.geminiConnections import (
        gemini_create_client,
        gemini_extract_skills,
        gemini_answer_question,
    )

from typing import Literal

pyautogui.FAILSAFE = False


# < Global Variables and logics

if run_in_background == True:
    pause_at_failed_question = False
    pause_before_submit = False
    run_non_stop = False

first_name = first_name.strip()
middle_name = middle_name.strip()
last_name = last_name.strip()
full_name = first_name + " " + middle_name + " " + last_name if middle_name else first_name + " " + last_name

useNewResume = True
randomly_answered_questions = set()

tabs_count = 1
easy_applied_count = 0
external_jobs_count = 0
failed_count = 0
skip_count = 0
dailyEasyApplyLimitReached = False

# LinkedIn daily Easy Apply cap dialog copy (new + older variants).
_EASY_APPLY_DAILY_LIMIT_PHRASES = (
    "you reached today's easy apply limit",
    "you reached todays easy apply limit",
    "you reached today’s easy apply limit",  # curly apostrophe
    "exceeded the daily application limit",
    "limit easy apply submissions",
)


def _normalize_limit_text(text: str) -> str:
    return (
        (text or "")
        .lower()
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("'", "'")
    )


def check_and_handle_easy_apply_daily_limit() -> bool:
    """
    If LinkedIn's Easy Apply daily-limit dialog is visible, dismiss it, set
    `dailyEasyApplyLimitReached`, and return True so the bot can stop cleanly.
    Best-effort and quiet on failure — must not break the normal apply path.
    """
    global dailyEasyApplyLimitReached
    if dailyEasyApplyLimitReached:
        return True

    try:
        safe_default_content()
    except Exception:
        pass

    haystack = ""
    try:
        haystack = _normalize_limit_text(driver.page_source or "")
    except Exception:
        haystack = ""

    found = any(phrase in haystack for phrase in _EASY_APPLY_DAILY_LIMIT_PHRASES)
    if not found:
        # Also check visible dialog/heading text (page_source can miss shadow UI).
        try:
            for el in driver.find_elements(
                By.XPATH,
                "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'easy apply limit') "
                "or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'daily application limit')]",
            ):
                try:
                    if el.is_displayed() and any(
                        p in _normalize_limit_text(el.text) for p in _EASY_APPLY_DAILY_LIMIT_PHRASES
                    ):
                        found = True
                        break
                except Exception:
                    continue
        except Exception:
            pass

    if not found:
        return False

    dailyEasyApplyLimitReached = True
    print_lg(
        "\n###############  Daily Easy Apply limit reached — stopping.  ###############\n"
        "LinkedIn message: You reached today's Easy Apply limit\n"
    )

    # Dismiss "Got it" / close so the overlay does not block shutdown.
    try:
        for label in ("Got it", "Got It"):
            if wait_span_click(driver, label, 1.5):
                buffer(0.3)
                return True
        for xp in (
            "//button[.//span[normalize-space()='Got it'] or normalize-space()='Got it']",
            "//button[contains(@aria-label,'Dismiss') or contains(@aria-label,'Close')]",
            "//button[contains(@class,'artdeco-modal__dismiss')]",
        ):
            for el in driver.find_elements(By.XPATH, xp):
                try:
                    if el.is_displayed() and pointer_click_el(el):
                        buffer(0.3)
                        return True
                except Exception:
                    continue
        try:
            actions.send_keys(Keys.ESCAPE).perform()
        except Exception:
            pass
    except Exception:
        pass
    return True


re_experience = re.compile(r"[(]?\s*(\d+)\s*[)]?\s*[-to]*\s*\d*[+]*\s*year[s]?", re.IGNORECASE)

desired_salary_lakhs = str(round(desired_salary / 100000, 2))
desired_salary_monthly = str(round(desired_salary / 12, 2))
desired_salary = str(desired_salary)

current_ctc_lakhs = str(round(current_ctc / 100000, 2))
current_ctc_monthly = str(round(current_ctc / 12, 2))
current_ctc = str(current_ctc)

notice_period_months = str(notice_period // 30)
notice_period_weeks = str(notice_period // 7)
notice_period = str(notice_period)

aiClient = None
##> ------ Dheeraj Deshwal : dheeraj9811 Email:dheeraj20194@iiitd.ac.in/dheerajdeshwal9811@gmail.com - Feature ------
about_company_for_ai = None  # TODO extract about company for AI
##<


def pace_easy_apply_total_elapsed(session_start: float) -> None:
    """
    After a successful Easy Apply submit, sleep if needed so the session lasted at least
    easy_apply_min_duration_sec–easy_apply_max_duration_sec (random target per application).
    Disabled when both settings are <= 0.
    """
    lo = float(easy_apply_min_duration_sec)
    hi = float(easy_apply_max_duration_sec)
    if lo <= 0 and hi <= 0:
        return
    if hi < lo:
        lo, hi = hi, lo
    target = uniform(lo, hi)
    elapsed = time.monotonic() - session_start
    remainder = target - elapsed
    if remainder > 0:
        print_lg(
            f"Easy Apply human pacing: pausing {remainder:.1f}s (target total {target:.1f}s, elapsed {elapsed:.1f}s)."
        )
        time.sleep(remainder)


# >


# Candidate selectors for a single job card. LinkedIn markup varies between classic
# /jobs/search/ (li[data-occludable-job-id]) and newer SDUI /jobs/search-results/.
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
_JOB_CARD_XPATH = _JOB_CARD_XPATH_CANDIDATES[0]

_GUEST_LAYOUT_XPATHS = (
    "//div[contains(@class,'base-search-card')]",
    "//ul[contains(@class,'jobs-search__results-list')]",
    "//a[contains(@href,'/authwall')]",
    "//button[normalize-space()='Sign in']",
    "//a[normalize-space()='Join now']",
)


def dump_debug_page() -> str | None:
    """Save the current page HTML for offline markup inspection when cards are missing."""
    try:
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "run_debug_page.html")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(driver.page_source)
        return out_path
    except Exception as e:
        print_lg(f"[runAiBot] Could not save debug page HTML: {e!s}")
        return None


def diagnose_missing_job_list() -> None:
    """Explain why the authenticated job list never appeared."""
    try:
        current_url = driver.current_url
    except Exception:
        current_url = "<unavailable>"

    print_lg(f"[runAiBot] No job cards found. Current URL: {current_url}")
    print_lg("[runAiBot] Job-card selector probe (matches per candidate):")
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
        print_lg(f"[runAiBot] Saved page HTML for inspection: {dump_path}")

    if "authwall" in current_url or "/login" in current_url or on_guest_layout:
        print_lg(
            "[runAiBot] You appear to be signed OUT of LinkedIn (guest/public results layout). "
            "The applier needs the logged-in search panel. Fixes:\n"
            "  1) Set safe_mode = False in config/settings.py so it uses your real Chrome profile, OR\n"
            "  2) Sign in manually in the opened browser before pressing 'Look's good, Continue'."
        )
    else:
        print_lg(
            "[runAiBot] The job list didn't render, or LinkedIn's markup changed. See the selector "
            "probe above and the saved HTML to update the card selector."
        )


def wait_for_job_cards(timeout: float = 25.0, poll: float = 0.8) -> list:
    """
    Wait for job cards, trying each candidate selector and nudging the lazy list to render.
    On success, sets `_JOB_CARD_XPATH` to the matching selector for later re-finds.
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
                    print_lg(f"[runAiBot] Matched job cards with selector: {xp}")
                _JOB_CARD_XPATH = xp
                return cards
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


def sdui_slot_text(prefix: str, job_id: str = "") -> str | None:
    """Read text from an SDUI detail slot such as JobDetails_AboutTheJob_<id>."""
    jid = (job_id or current_job_id(driver) or "").strip()
    xps = []
    if jid:
        xps.append(f"//*[@componentkey='{prefix}{jid}']")
    xps.append(f"//*[starts-with(@componentkey,'{prefix}')]")
    for xp in xps:
        try:
            for el in driver.find_elements(By.XPATH, xp):
                try:
                    text = (el.text or "").strip()
                except Exception:
                    text = ""
                if text:
                    return text
        except Exception:
            continue
    return None


def sdui_card_already_applied(job: WebElement) -> bool:
    """True if an SDUI card shows an Applied status (not the Easy Apply badge)."""
    try:
        raw = job.text or ""
    except Exception:
        return False
    for line in raw.splitlines():
        s = line.strip().lower()
        if s == "applied" or s.startswith("applied "):
            return True
    return False


# Pointer-lifecycle click — SDUI often ignores a bare element.click().
_POINTER_CLICK_JS = r"""
var el = arguments[0];
if (!el) return false;
try { el.scrollIntoView({block:'center', inline:'nearest'}); } catch (e) {}
var opts = {bubbles:true, cancelable:true, view:window, buttons:1};
['pointerdown','mousedown','pointerup','mouseup','click'].forEach(function(t){
  try { el.dispatchEvent(new MouseEvent(t, opts)); } catch (e) {}
});
return true;
"""

_DEEP_FIND_AND_CLICK_JS = r"""
function __roots(){
  var roots=[document];
  var host=document.querySelector('[data-testid="interop-shadowdom"]');
  if(host && host.shadowRoot) roots.push(host.shadowRoot);
  var ifr=document.querySelector('iframe[data-testid="interop-iframe"]');
  if(ifr){ try{ if(ifr.contentDocument) roots.push(ifr.contentDocument); }catch(e){} }
  return roots;
}
function __deepAll(sel){
  var out=[];
  function walk(root, depth){
    if(!root || depth>25) return;
    var nodes=[];
    try{ nodes=root.querySelectorAll(sel);}catch(e){}
    for(var i=0;i<nodes.length;i++) out.push(nodes[i]);
    var all=[];
    try{ all=root.querySelectorAll('*');}catch(e){}
    for(var j=0;j<all.length;j++){ if(all[j].shadowRoot) walk(all[j].shadowRoot, depth+1); }
    var ifr=[];
    try{ ifr=root.querySelectorAll('iframe');}catch(e){}
    for(var k=0;k<ifr.length;k++){ try{ if(ifr[k].contentDocument) walk(ifr[k].contentDocument, depth+1); }catch(e){} }
  }
  var roots=__roots();
  for(var r=0;r<roots.length;r++) walk(roots[r], 0);
  return out;
}
function __visible(el){
  if(!el) return false;
  try{
    var st=window.getComputedStyle(el);
    if(st && (st.display==='none' || st.visibility==='hidden' || st.opacity==='0')) return false;
    var r=el.getBoundingClientRect();
    return r.width>2 && r.height>2;
  }catch(e){ return true; }
}
function __isJobCard(el){
  var n=el;
  for(var i=0;i<12 && n;i++){
    var ck=(n.getAttribute && n.getAttribute('componentkey')) || '';
    if(ck.indexOf('job-card-component-ref-')===0) return true;
    if(ck.toLowerCase().indexOf('filter')>=0) return true;
    n=n.parentElement;
  }
  return false;
}
function __pointerClick(el){
  if(!el) return false;
  try { el.scrollIntoView({block:'center', inline:'nearest'}); } catch (e) {}
  var opts = {bubbles:true, cancelable:true, view:window, buttons:1};
  ['pointerdown','mousedown','pointerup','mouseup','click'].forEach(function(t){
    try { el.dispatchEvent(new MouseEvent(t, opts)); } catch (e) {}
  });
  try { el.click(); } catch (e) {}
  return true;
}
var mode = arguments[0];
var want = (arguments[1]||'').toLowerCase();
var candidates=[];
if(mode==='easy-apply-btn'){
  candidates = __deepAll('button,a,[role="button"],[aria-label]').filter(function(el){
    if(__isJobCard(el)) return false;
    var al=((el.getAttribute('aria-label')||'')+'').toLowerCase();
    var tx=((el.innerText||el.textContent||'')+'').trim().toLowerCase();
    if(al.indexOf('filter')>=0) return false;
    if(al.indexOf('easy apply to')===0 || al.indexOf('linkedin apply to')===0) return true;
    if(al.indexOf('easy apply')>=0 && al.indexOf('filter')<0) return true;
    if((el.getAttribute('href')||'').indexOf('openSDUIApplyFlow=true')>=0) return true;
    if(tx==='easy apply' || (tx.indexOf('easy apply')===0 && tx.length<24)) return true;
    return false;
  });
} else if(mode==='modal'){
  candidates = __deepAll(
    '.jobs-easy-apply-modal, [class*="easy-apply-modal"], [data-test-modal-id], div[role="dialog"], .artdeco-modal, form'
  ).filter(function(el){
    if(!__visible(el)) return false;
    if(el.querySelector && (
         el.querySelector('[data-test-form-element]') ||
         el.querySelector('input,select,textarea') ||
         el.querySelector('button')
       )) return true;
    var tx=((el.innerText||el.textContent||'')+'').toLowerCase();
    return tx.indexOf('submit')>=0 || tx.indexOf('next')>=0 || tx.indexOf('review')>=0;
  });
} else if(mode==='btn-text'){
  candidates = __deepAll('button, [role="button"], a').filter(function(el){
    if(!__visible(el)) return false;
    var al=((el.getAttribute('aria-label')||'')+'').toLowerCase();
    var tx=((el.innerText||el.textContent||'')+'').trim().toLowerCase().replace(/\s+/g,' ');
    if(want && (al.indexOf(want)>=0 || tx===want || tx.indexOf(want)===0)) return true;
    return false;
  });
}
if(!candidates.length) return false;
return __pointerClick(candidates[0]);
"""


def deep_find_and_click(mode: str, text: str = "") -> bool:
    """Find + click in one JS walk (pierces shadow roots / same-origin iframes)."""
    try:
        return bool(driver.execute_script(_DEEP_FIND_AND_CLICK_JS, mode, text))
    except Exception:
        return False


def dump_easy_apply_debug(job_id: str = "") -> None:
    # `driver.page_source` (used below) cannot see into shadow roots at all, so it will
    # always show SDUI "interop" hosts as empty even when they DO contain the modal.
    # Run the shadow/iframe-aware diagnostic first and log it — this is the only way to
    # tell "nothing rendered" apart from "it rendered somewhere page_source can't show".
    try:
        report = _diagnose_easy_apply(driver)
        print_lg(f"[runAiBot] Easy Apply interop diagnostic: {report}")
    except Exception as e:
        report = {"error": str(e)}
        print_lg(f"[runAiBot] Easy Apply interop diagnostic failed: {e!s}")

    try:
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
        os.makedirs(out_dir, exist_ok=True)
        name = f"easy_apply_debug_{job_id or 'unknown'}.html"
        path = os.path.join(out_dir, name)
        try:
            current_url = driver.current_url
        except Exception:
            current_url = "<unavailable>"
        chunks = [
            f"<!-- runAiBot diagnostic: url={current_url!r} interop_report={report!r} -->\n",
            driver.page_source,
        ]
        # Also capture same-origin iframe documents (where SDUI Easy Apply often lives).
        try:
            iframes = driver.find_elements(By.CSS_SELECTOR, "iframe")
        except Exception:
            iframes = []
        for i, ifr in enumerate(iframes):
            try:
                src = ifr.get_attribute("src") or ifr.get_attribute("data-testid") or f"iframe-{i}"
                driver.switch_to.frame(ifr)
                chunks.append(f"\n\n<!-- ===== IFRAME {i}: {src} ===== -->\n")
                chunks.append(driver.page_source)
            except Exception as e:
                chunks.append(f"\n\n<!-- ===== IFRAME {i} unavailable: {e!s} ===== -->\n")
            finally:
                safe_default_content()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(chunks))
        print_lg(f"[runAiBot] Saved Easy Apply debug HTML: {path}")
    except Exception as e:
        print_lg(f"[runAiBot] Could not save Easy Apply debug HTML: {e!s}")
        safe_default_content()


def safe_default_content() -> None:
    try:
        driver.switch_to.default_content()
    except Exception:
        pass


def pointer_click_el(el) -> bool:
    """
    Click `el` as reliably as possible.
    Selenium's native `.click()` sends a real (trusted) OS-level click, which is what
    anchor-based controls like "Easy Apply to this job" need to reliably trigger both
    the SPA router's onClick handler AND (if that handler doesn't intercept) normal link
    navigation — a synthetic `dispatchEvent(new MouseEvent(...))` is untrusted and some
    apps' click handlers/guards silently ignore or short-circuit on untrusted events.
    Only fall back to the JS pointer-event dispatch when native click can't land (e.g.
    an overlay intercepts it), which is common in SDUI layouts.
    """
    try:
        scroll_to_view(driver, el)
    except Exception:
        pass
    try:
        el.click()
        return True
    except Exception:
        pass
    try:
        driver.execute_script(_POINTER_CLICK_JS, el)
        return True
    except Exception:
        return False


def click_easy_apply_button() -> bool:
    """
    Click the job-detail Easy Apply control only (never job-card badges or filter pills).
    """
    safe_default_content()

    legacy = (
        ".//button[contains(@class,'jobs-apply-button') and contains(@class,'artdeco-button--3') "
        "and contains(@aria-label,'Easy')]"
    )
    if try_xp(driver, legacy):
        buffer(1.0)
        return True

    # Prefer detail-pane scoped selectors (scaffold detail / job top card actions).
    detail_scopes = (
        "//div[contains(@class,'scaffold-layout__detail')]",
        "//div[contains(@class,'jobs-details')]",
        "//div[contains(@class,'job-view-layout')]",
        "//main",
        "",
    )
    relative_xps = (
        ".//*[starts-with(@aria-label,'Easy Apply to')]",
        ".//*[starts-with(@aria-label,'LinkedIn Apply to')]",
        ".//button[contains(@aria-label,'Easy Apply')]",
        ".//a[contains(@href,'openSDUIApplyFlow=true')]",
        ".//button[contains(@class,'jobs-apply-button')]",
        ".//button[.//span[normalize-space()='Easy Apply']]",
        ".//a[.//span[normalize-space()='Easy Apply']]",
        ".//*[@role='button' and normalize-space(.)='Easy Apply']",
        ".//button[normalize-space(.)='Easy Apply']",
    )

    for scope in detail_scopes:
        for rel in relative_xps:
            # rel is like ".//button..."; with a scope → "//scope//button..."
            if scope:
                xp = scope + (rel[1:] if rel.startswith(".") else "//" + rel.lstrip("/"))
            else:
                xp = rel[1:] if rel.startswith(".") else rel
            try:
                for el in driver.find_elements(By.XPATH, xp):
                    try:
                        # Skip filter chips / job cards
                        ck = ""
                        try:
                            anc = el.find_element(
                                By.XPATH,
                                "./ancestor-or-self::*[@componentkey][1]",
                            )
                            ck = (anc.get_attribute("componentkey") or "").lower()
                        except Exception:
                            pass
                        if "job-card-component-ref-" in ck or "filter" in ck:
                            continue
                        al = (el.get_attribute("aria-label") or "").lower()
                        if "filter" in al:
                            continue
                        if not el.is_displayed():
                            continue
                    except Exception:
                        pass
                    if pointer_click_el(el):
                        buffer(1.2)
                        return True
            except Exception:
                continue

    if deep_find_and_click("easy-apply-btn"):
        buffer(1.2)
        return True
    return False


# NOTE: The real modal-finding logic (main document, shadow-DOM "interop" hosts, and
# LinkedIn's same-origin bridge iframe) lives in modules/easy_apply_flow.py — a
# dedicated helper module kept OUT of the shared/HR-bot code paths so this fix can't
# touch hrAiBot.py. Thin wrappers below keep the rest of this file unchanged.
_looks_like_easy_apply_root = looks_like_easy_apply_root


def wait_for_easy_apply_modal(timeout: float = 18.0):
    """
    Wait for the real Easy Apply modal, wherever LinkedIn rendered it (classic main-document
    modal, shadow-DOM "interop" host, or same-origin bridge iframe). See
    modules/easy_apply_flow.find_easy_apply_modal for details.
    Leaves driver inside an iframe when the modal is there; caller must safe_default_content().
    """
    return find_easy_apply_modal(driver, timeout=timeout)


def modal_click_action(modal, labels: list[str], timeout: float = 0.6) -> bool:
    """Click Next / Review / Submit inside the current Easy Apply context (quiet, frame-aware)."""
    search_root = modal if modal is not None else driver
    for label in labels:
        for xp in (
            f".//button[contains(@aria-label,'{label}')]",
            f".//button[.//span[normalize-space()='{label}']]",
            f".//span[normalize-space(.)='{label}']/ancestor::button[1]",
            f".//button[normalize-space(.)='{label}']",
            f".//*[@role='button' and (normalize-space(.)='{label}' or .//span[normalize-space()='{label}'])]",
            f".//span[normalize-space(.)='{label}']",
            # Also search from document root of current frame (footer sometimes outside modal subtree)
            f"//button[contains(@aria-label,'{label}')]",
            f"//button[.//span[normalize-space()='{label}']]",
            f"//span[normalize-space(.)='{label}']/ancestor::button[1]",
        ):
            try:
                # Prefer scoped search; absolute xpaths still work from an element via driver
                if xp.startswith("//"):
                    el = driver.find_element(By.XPATH, xp)
                else:
                    el = search_root.find_element(By.XPATH, xp)
                if pointer_click_el(el):
                    buffer(0.35)
                    return True
            except Exception:
                continue
        # Silent short wait (avoid spamming "Click Failed!" for every label)
        try:
            el = WebDriverWait(driver, max(0.2, timeout)).until(
                EC.presence_of_element_located((By.XPATH, f'.//span[normalize-space(.)="{label}"]'))
            )
            if pointer_click_el(el):
                buffer(0.35)
                return True
        except Exception:
            pass
        if deep_find_and_click("btn-text", label.lower()):
            buffer(0.35)
            return True
    return False


def complete_easy_apply(
    job_id: str,
    work_location: str,
    description: str,
) -> tuple[bool, object, str, set, bool]:
    """
    Drive the Easy Apply modal end-to-end while staying in the correct frame.
    Returns (success, date_applied, resume, questions_list, uploaded).
    """
    global pause_before_submit, useNewResume
    date_applied: object = "Pending"
    resume = "Previous resume"
    questions_list: set = set()
    uploaded = False
    modal = None

    try:
        url_before_click = driver.current_url
    except Exception:
        url_before_click = "<unavailable>"

    if not click_easy_apply_button():
        return False, date_applied, resume, questions_list, uploaded

    try:
        buffer(0.6)  # give the SPA a beat to react before we start polling for the modal
        url_after_click = driver.current_url
    except Exception:
        url_after_click = "<unavailable>"
    if url_after_click != url_before_click:
        print_lg(f"[runAiBot] URL changed after Easy Apply click: {url_before_click} -> {url_after_click}")
    else:
        print_lg(
            f"[runAiBot] URL unchanged after Easy Apply click ({url_after_click}); modal (if any) is an in-place overlay."
        )

    # LinkedIn may show the daily-limit dialog instead of the Easy Apply form.
    if check_and_handle_easy_apply_daily_limit():
        return False, date_applied, resume, questions_list, uploaded

    try:
        modal = wait_for_easy_apply_modal(timeout=18.0)
        if modal is None:
            if check_and_handle_easy_apply_daily_limit():
                return False, date_applied, resume, questions_list, uploaded
            dump_easy_apply_debug(job_id)
            raise Exception(
                "Easy Apply was clicked but the application modal did not open. "
                "See logs/easy_apply_debug_*.html"
            )

        # Prefer classic modal root when available in the current frame
        try:
            classic = driver.find_elements(By.CLASS_NAME, "jobs-easy-apply-modal")
            if classic:
                modal = classic[0]
        except Exception:
            pass

        if not _looks_like_easy_apply_root(modal):
            if check_and_handle_easy_apply_daily_limit():
                return False, date_applied, resume, questions_list, uploaded
            # Wrong root (e.g. empty shell) — dump and fail clearly
            dump_easy_apply_debug(job_id)
            raise Exception(
                "Opened a shell that is not a real Easy Apply form "
                "(no questions/inputs). See logs/easy_apply_debug_*.html"
            )

        print_lg("[runAiBot] Easy Apply modal opened; filling form…")
        pace_start = time.monotonic()

        for step in range(1, 16):
            try:
                before = len(questions_list)
                questions_list = answer_questions(
                    modal, questions_list, work_location, job_description=description
                )
                if len(questions_list) > before:
                    print_lg(
                        f"[runAiBot] Filled/answered {len(questions_list) - before} field(s) on step {step}."
                    )
                elif step == 1:
                    # First page often pre-filled; still log for clarity
                    try:
                        n_fields = len(
                            modal.find_elements(
                                By.CSS_SELECTOR, "[data-test-form-element], input, select, textarea"
                            )
                        )
                    except Exception:
                        n_fields = -1
                    print_lg(
                        f"[runAiBot] Step {step}: no new answers written "
                        f"(form fields visible≈{n_fields}; may already be pre-filled)."
                    )
            except StaleElementReferenceException:
                # The SDUI form re-rendered under us (shadow-DOM/iframe content swap).
                # Re-find the modal root wherever it now lives and retry this step once.
                print_lg(f"[runAiBot] Modal went stale on step {step}; re-finding it…")
                refreshed = refresh_easy_apply_modal(driver, timeout=6.0)
                if refreshed is not None:
                    modal = refreshed
                    try:
                        questions_list = answer_questions(
                            modal, questions_list, work_location, job_description=description
                        )
                    except Exception as e:
                        print_lg(f"[runAiBot] answer_questions retry after stale modal (step {step}): {e!s}")
            except Exception as e:
                print_lg(f"[runAiBot] answer_questions step {step}: {e!s}")

            if useNewResume and not uploaded:
                try:
                    uploaded, resume = upload_resume(modal, default_resume_path)
                except Exception:
                    pass

            # Prefer Next early; Submit/Review when those are the only actions
            # Check presence cheaply, then click in priority order for this page.
            clicked = False
            # Submit
            if modal_click_action(
                modal,
                ["Submit application", "Submit Application"],
                timeout=0.35,
            ):
                date_applied = datetime.now()
                # "Application sent" / Done is often a separate main-document dialog, not
                # inside the Easy Apply shadow modal — dismiss it so it can't block pagination.
                if not dismiss_application_sent(timeout=2.5):
                    if not modal_click_action(modal, ["Done"], timeout=1.0):
                        try:
                            actions.send_keys(Keys.ESCAPE).perform()
                        except Exception:
                            pass
                pace_easy_apply_total_elapsed(pace_start)
                print_lg(f"[runAiBot] Submitted Easy Apply for job {job_id}.")
                return True, date_applied, resume, questions_list, uploaded

            if modal_click_action(modal, ["Review", "Review your application"], timeout=0.35):
                clicked = True
                if pause_before_submit:
                    decision = pyautogui.confirm(
                        "1. Please verify your information.\n"
                        "2. If you edited something, please return to this final screen.\n"
                        '3. DO NOT CLICK "Submit Application".\n\n'
                        'You can turn off "Pause before submit" in config.\n'
                        'To TEMPORARILY disable pausing, click "Disable Pause"',
                        "Confirm your information",
                        ["Disable Pause", "Discard Application", "Submit Application"],
                    )
                    if decision == "Discard Application":
                        raise Exception("Job application discarded by user!")
                    if decision == "Disable Pause":
                        pause_before_submit = False
                try:
                    follow_company(modal)
                except Exception:
                    pass
                buffer(click_gap)
                continue

            if modal_click_action(modal, ["Next", "Continue", "Continue applying"], timeout=0.5):
                clicked = True
                buffer(click_gap)
                # Re-find the modal root after Next — SDUI steps can re-render the whole
                # form (main document, shadow-DOM host, or bridge iframe), which would
                # otherwise leave `modal` pointing at a stale/disconnected element.
                try:
                    refreshed = refresh_easy_apply_modal(driver, timeout=4.0)
                    if refreshed is not None:
                        modal = refreshed
                except Exception:
                    pass
                continue

            if not clicked and pause_at_failed_question:
                screenshot(driver, job_id, "Needed manual intervention for failed question")
                pyautogui.alert(
                    "Couldn't find Next/Review/Submit.\n"
                    "Please finish this step in the browser, then click Continue.\n"
                    "DO NOT close the Easy Apply modal.",
                    "Help Needed",
                    "Continue",
                )
                continue

            if not clicked:
                dump_easy_apply_debug(job_id)
                raise Exception(
                    f"Stuck on Easy Apply step {step}: no Next/Review/Submit control found. "
                    "See logs/easy_apply_debug_*.html"
                )

        raise Exception("Easy Apply exceeded max steps without Submit.")
    finally:
        safe_default_content()


def click_external_apply_button() -> bool:
    """Click external Apply (company website) for legacy or SDUI detail panes."""
    safe_default_content()
    for xp in (
        ".//button[contains(@class,'jobs-apply-button') and contains(@class, 'artdeco-button--3')]",
        "//a[contains(@aria-label,'Apply on company website')]",
        "//button[contains(@aria-label,'Apply on company website')]",
        "//a[.//span[normalize-space()='Apply']]",
        "//*[@role='button' and .//span[normalize-space()='Apply'] " "and not(contains(.,'Easy Apply'))]",
    ):
        try:
            el = WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.XPATH, xp)))
            if pointer_click_el(el):
                return True
        except Exception:
            continue
    return False


# < Login Functions
def is_logged_in_LN() -> bool:
    """
    Function to check if user is logged-in in LinkedIn
    * Returns: `True` if user is logged-in or `False` if not
    """
    if driver.current_url == "https://www.linkedin.com/feed/":
        return True
    if try_linkText(driver, "Sign in"):
        return False
    if try_xp(driver, '//button[@type="submit" and contains(text(), "Sign in")]'):
        return False
    if try_linkText(driver, "Join now"):
        return False
    print_lg("Didn't find Sign in link, so assuming user is logged in!")
    return True


def login_LN() -> None:
    """
    Function to login for LinkedIn
    * Tries to login using given `username` and `password` from `secrets.py`
    * If failed, tries to login using saved LinkedIn profile button if available
    * If both failed, asks user to login manually
    """
    # Find the username and password fields and fill them with user credentials
    driver.get("https://www.linkedin.com/login")
    if username == "username@example.com" and password == "example_password":
        pyautogui.alert(
            "User did not configure username and password in secrets.py, hence can't login automatically! Please login manually!",
            "Login Manually",
            "Okay",
        )
        print_lg(
            "User did not configure username and password in secrets.py, hence can't login automatically! Please login manually!"
        )
        manual_login_retry(is_logged_in_LN, 2)
        return
    try:
        wait.until(EC.presence_of_element_located((By.LINK_TEXT, "Forgot password?")))
        try:
            text_input_by_ID(driver, "username", username, 1)
        except Exception:
            print_lg("Couldn't find username field.")
        try:
            text_input_by_ID(driver, "password", password, 1)
        except Exception:
            print_lg("Couldn't find password field.")
        # Find the login submit button and click it
        driver.find_element(By.XPATH, '//button[@type="submit" and contains(text(), "Sign in")]').click()
    except Exception:
        try:
            profile_button = find_by_class(driver, "profile__details")
            profile_button.click()
        except Exception:
            print_lg("Couldn't Login!")

    try:
        # Wait until successful redirect, indicating successful login
        wait.until(
            EC.url_to_be("https://www.linkedin.com/feed/")
        )  # wait.until(EC.presence_of_element_located((By.XPATH, '//button[normalize-space(.)="Start a post"]')))
        return print_lg("Login successful!")
    except Exception:
        print_lg(
            "Seems like login attempt failed! Possibly due to wrong credentials or already logged in! Try logging in manually!"
        )
        manual_login_retry(is_logged_in_LN, 2)


# >


def get_applied_job_ids() -> set[str]:
    """
    Function to get a `set` of applied job's Job IDs
    * Returns a set of Job IDs from existing applied jobs history csv file
    """
    job_ids: set[str] = set()
    try:
        with open(file_name, "r", encoding="utf-8") as file:
            reader = csv.reader(file)
            for row in reader:
                job_ids.add(row[0])
    except FileNotFoundError:
        print_lg(f"The CSV file '{file_name}' does not exist.")
    return job_ids


def set_search_location() -> None:
    """
    Function to set search location
    """
    if search_location.strip():
        try:
            print_lg(f'Setting search location as: "{search_location.strip()}"')
            search_location_ele = try_xp(
                driver, ".//input[@aria-label='City, state, or zip code'and not(@disabled)]", False
            )  #  and not(@aria-hidden='true')]")
            if not search_location_ele:
                raise ElementNotInteractableException("City, state, or zip code input not found")
            text_input(actions, search_location_ele, search_location, "Search Location")
        except ElementNotInteractableException:
            try_xp(driver, ".//label[@class='jobs-search-box__input-icon jobs-search-box__keywords-label']")
            actions.send_keys(Keys.TAB, Keys.TAB).perform()
            actions.key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
            actions.send_keys(search_location.strip()).perform()
            sleep(2)
            actions.send_keys(Keys.ENTER).perform()
            try_xp(driver, ".//button[@aria-label='Cancel']")
        except Exception as e:
            try_xp(driver, ".//button[@aria-label='Cancel']")
            print_lg("Failed to update search location, continuing with default location!", e)


_ALL_FILTERS_XPATH = (
    '//button[normalize-space()="All filters"]'
    ' | //button[contains(normalize-space(.), "All filters")]'
    ' | //button[contains(translate(@aria-label, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"), "all filters")]'
    ' | //span[normalize-space()="All filters"]/ancestor::button[1]'
)


def open_jobs_all_filters_panel(wait_time: float = 20.0) -> None:
    """
    LinkedIn job search "All filters" control text/aria-label varies; try a union XPath.
    """
    btn = WebDriverWait(driver, wait_time).until(EC.element_to_be_clickable((By.XPATH, _ALL_FILTERS_XPATH)))
    scroll_to_view(driver, btn)
    btn.click()


_SHOW_RESULTS_XPATHS = (
    '//button[contains(translate(@aria-label, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"), "apply current filters to show")]',
    '//button[contains(translate(@aria-label, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"), "show results")]',
    '//button[contains(translate(@aria-label, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"), "apply current filters")]',
    '//span[contains(translate(normalize-space(.), "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"), "show results")]/ancestor::button[1]',
)


def click_show_results_after_filters() -> None:
    last: Exception | None = None
    for xp in _SHOW_RESULTS_XPATHS:
        try:
            el = WebDriverWait(driver, 6).until(EC.element_to_be_clickable((By.XPATH, xp)))
            scroll_to_view(driver, el)
            el.click()
            return
        except Exception as e:
            last = e
    raise last if last else TimeoutException("Show results / apply filters button not found")


def navigate_to_job_search(keywords: str) -> None:
    """
    Open LinkedIn job search for `keywords`.

    When use_search_results_url is True (default), opens /jobs/search-results/ with
    filters encoded in the URL. Otherwise uses legacy /jobs/search/ + apply_filters().
    """
    if use_search_results_url:
        ui_only = warn_if_ui_only_filters()
        if ui_only:
            print_lg(
                "Note: these filters are only applied via the legacy All-filters UI and are "
                f"ignored in search-results URL mode: {', '.join(ui_only)}"
            )
        print_lg(
            "\n________________________________________________________________________________________________________________________\n"
        )
        print_lg(f'\n>>>> Now searching for "{keywords}" <<<<\n\n')
        url = build_jobs_search_url(keywords)
        loc_note = f" geoId={search_geo_id}" if (search_geo_id or "").strip() else ""
        print_lg(f'Opening search-results URL ({search_location or "no location label"}{loc_note}):')
        print_lg(url)
        driver.get(url)
        buffer(2 if click_gap < 1 else 1)
    else:
        print_lg(
            "\n________________________________________________________________________________________________________________________\n"
        )
        print_lg(f'\n>>>> Now searching for "{keywords}" (legacy /jobs/search/) <<<<\n\n')
        driver.get(build_jobs_search_url(keywords))
        apply_filters()
        return

    global pause_after_filters
    if pause_after_filters and "Turn off Pause after search" == pyautogui.confirm(
        "These are your configured search results and filters (from the URL). "
        "You can still adjust filters in the browser while this dialog is open. "
        "Any changes later could cause errors and skip this search run.",
        "Please check your results",
        ["Turn off Pause after search", "Look's good, Continue"],
    ):
        pause_after_filters = False


def apply_filters() -> None:
    """
    Function to apply job search filters
    """
    set_search_location()

    try:
        recommended_wait = 1 if click_gap < 1 else 0

        open_jobs_all_filters_panel(wait_time=25.0)
        buffer(recommended_wait)

        wait_span_click(driver, sort_by)
        wait_span_click(driver, date_posted)
        buffer(recommended_wait)

        multi_sel_noWait(driver, experience_level)
        multi_sel_noWait(driver, companies, actions)
        if experience_level or companies:
            buffer(recommended_wait)

        multi_sel_noWait(driver, job_type)
        multi_sel_noWait(driver, on_site)
        if job_type or on_site:
            buffer(recommended_wait)

        if easy_apply_only:
            boolean_button_click(driver, actions, "Easy Apply")

        multi_sel_noWait(driver, location)
        multi_sel_noWait(driver, industry)
        if location or industry:
            buffer(recommended_wait)

        multi_sel_noWait(driver, job_function)
        multi_sel_noWait(driver, job_titles)
        if job_function or job_titles:
            buffer(recommended_wait)

        if under_10_applicants:
            boolean_button_click(driver, actions, "Under 10 applicants")
        if in_your_network:
            boolean_button_click(driver, actions, "In your network")
        if fair_chance_employer:
            boolean_button_click(driver, actions, "Fair Chance Employer")

        wait_span_click(driver, salary)
        buffer(recommended_wait)

        multi_sel_noWait(driver, benefits)
        multi_sel_noWait(driver, commitments)
        if benefits or commitments:
            buffer(recommended_wait)

        click_show_results_after_filters()

        global pause_after_filters
        if pause_after_filters and "Turn off Pause after search" == pyautogui.confirm(
            "These are your configured search results and filter. It is safe to change them while this dialog is open, any changes later could result in errors and skipping this search run.",
            "Please check your results",
            ["Turn off Pause after search", "Look's good, Continue"],
        ):
            pause_after_filters = False

    except Exception as e:
        print_lg("Setting the preferences failed!")
        pyautogui.confirm(
            f"Faced error while applying filters. Please make sure correct filters are selected, click on show results and click on any button of this dialog, I know it sucks. Can't turn off Pause after search when error occurs! ERROR: {e}",
            "Filter error",
            ["Doesn't look good, but Continue XD", "Look's good, Continue"],
        )


def dismiss_application_sent(timeout: float = 2.5) -> bool:
    """
    Close LinkedIn's post-submit "Application sent" confirmation (Done / X).

    After Submit, LinkedIn often replaces the Easy Apply form with a separate confirmation
    dialog in the main document (or another overlay). Searching for "Done" only inside the
    old Easy Apply shadow modal misses it — leaving the dialog open blocks pagination clicks.
    """
    safe_default_content()
    deadline = time.time() + max(0.5, timeout)
    dismissed = False
    while time.time() < deadline:
        # Visible "Done" on the confirmation card
        if wait_span_click(driver, "Done", 0.6):
            dismissed = True
            buffer(0.35)
            break
        if modal_click_action(None, ["Done"], timeout=0.35):
            dismissed = True
            break
        if deep_find_and_click("btn-text", "done"):
            dismissed = True
            buffer(0.35)
            break
        try:
            for xp in (
                "//button[.//span[normalize-space()='Done'] or normalize-space()='Done']",
                "//*[@role='button' and (normalize-space()='Done' or .//span[normalize-space()='Done'])]",
                "//h2[contains(.,'Application sent')]/ancestor::*[contains(@class,'modal') or @role='dialog'][1]"
                "//button[contains(@aria-label,'Dismiss') or contains(@aria-label,'Close') or contains(@class,'artdeco-modal__dismiss')]",
                "//*[contains(.,'Application sent')]/ancestor::*[@role='dialog'][1]"
                "//button[contains(@aria-label,'Dismiss') or contains(@aria-label,'Close')]",
            ):
                for el in driver.find_elements(By.XPATH, xp):
                    try:
                        if el.is_displayed() and pointer_click_el(el):
                            dismissed = True
                            buffer(0.35)
                            break
                    except Exception:
                        continue
                if dismissed:
                    break
        except Exception:
            pass
        if dismissed:
            break
        try:
            actions.send_keys(Keys.ESCAPE).perform()
        except Exception:
            pass
        buffer(0.25)

    # If confirmation text is gone, treat as cleared even when Done click was ambiguous
    try:
        still = driver.find_elements(
            By.XPATH, "//*[contains(normalize-space(.),'Application sent') or contains(normalize-space(.),'Your application was sent')]"
        )
        if not any(e.is_displayed() for e in still):
            return True
    except Exception:
        pass
    return dismissed


def get_page_info() -> tuple[WebElement | None, int | None]:
    """
    Function to get pagination element and current page number.

    LinkedIn's jobs search UI has changed classes over time (classic artdeco pagination,
    jobs-search-pagination, and newer search-results layouts). Prefer aria-label-based
    page buttons when the old container classes are missing.
    """
    try:
        # Pagination sits at the bottom and is often lazy-rendered until scrolled into view.
        try:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        except Exception:
            pass
        buffer(0.6)

        pagination_element = None
        try:
            pagination_element = try_find_by_classes(
                driver,
                [
                    "jobs-search-pagination__pages",
                    "jobs-search-pagination",
                    "artdeco-pagination",
                    "artdeco-pagination__pages",
                ],
            )
        except Exception:
            pagination_element = None

        if pagination_element is None:
            # Newer LinkedIn layouts: page controls exist without the old container classes.
            page_controls = driver.find_elements(
                By.XPATH,
                "//button[starts-with(@aria-label, 'Page ')]"
                " | //a[starts-with(@aria-label, 'Page ')]"
                " | //button[@aria-label='Next' or contains(@aria-label, 'Next')]"
                " | //a[@aria-label='Next' or contains(@aria-label, 'Next')]"
                " | //*[@role='button' and (normalize-space()='Next' or starts-with(normalize-space(.),'Next'))]"
                " | //button[normalize-space()='1' or normalize-space()='2']"
                " | //a[normalize-space()='1' or normalize-space()='2']"
                " | //*[@role='button' and (normalize-space()='1' or normalize-space()='2')]",
            )
            if page_controls:
                for ancestor_xp in (
                    "./ancestor::nav[1]",
                    "./ancestor::*[contains(@class,'pagination')][1]",
                    "./ancestor::*[.//*[normalize-space()='Next' or starts-with(normalize-space(.),'Next')]][1]",
                    "./..",
                ):
                    try:
                        pagination_element = page_controls[0].find_element(By.XPATH, ancestor_xp)
                        break
                    except Exception:
                        continue
                if pagination_element is None:
                    pagination_element = page_controls[0]

        if pagination_element is None:
            raise ValueError("Failed to find an element with given classes")

        scroll_to_view(driver, pagination_element)

        current_page = None
        for xp in (
            ".//button[contains(@class, 'active')]",
            ".//button[@aria-current='true' or @aria-current='page']",
            ".//*[@aria-current='true' or @aria-current='page']",
            ".//*[contains(@class, 'active') and (self::button or self::a or @role='button')]",
            ".//button[starts-with(@aria-label, 'Page ') and (@aria-current or contains(@class,'active'))]",
        ):
            try:
                active = pagination_element.find_element(By.XPATH, xp)
                raw = (active.text or "").strip()
                if not raw:
                    label = active.get_attribute("aria-label") or ""
                    raw = label.replace("Page", "").strip()
                # Active control text can be "1" or "1\n" or include extra labels
                digits = "".join(ch for ch in raw.split()[0] if ch.isdigit()) if raw else ""
                if digits:
                    current_page = int(digits)
                    break
            except Exception:
                continue

        if current_page is None:
            # Last resort: any selected page control in the document.
            active = driver.find_element(
                By.XPATH,
                "//button[starts-with(@aria-label, 'Page ') and (@aria-current='true' or @aria-current='page' or contains(@class,'active'))]"
                " | //a[starts-with(@aria-label, 'Page ') and (@aria-current='true' or @aria-current='page' or contains(@class,'active'))]"
                " | //*[@role='button' and (@aria-current='true' or @aria-current='page') and string-length(normalize-space()) < 4]",
            )
            raw = (active.text or "").strip()
            if not raw:
                label = active.get_attribute("aria-label") or ""
                raw = label.replace("Page", "").strip()
            digits = "".join(ch for ch in raw.split()[0] if ch.isdigit()) if raw else ""
            current_page = int(digits)
    except Exception as e:
        print_lg("Failed to find Pagination element, hence couldn't scroll till end!")
        pagination_element = None
        current_page = None
        print_lg(e)
    return pagination_element, current_page


def go_to_next_jobs_page(current_page: int | None) -> bool:
    """
    Click the next jobs-results page control. Returns True if a next-page control was clicked.

    Tries (in order): dismiss leftover Application-sent dialog, Page N+1 control, Next,
    then URL `start=` fallback. Re-queries the DOM so stale nodes are not reused.
    """
    # Leftover "Application sent" / Done overlays intercept pagination clicks.
    try:
        if dismiss_application_sent(timeout=2.0):
            print_lg("[runAiBot] Dismissed post-apply confirmation before pagination.")
    except Exception as e:
        print_lg(f"[runAiBot] Post-apply dismiss before pagination: {e!s}")

    pagination_element, page = get_page_info()
    if page is not None:
        current_page = page
    if current_page is None:
        current_page = 1
    next_page = current_page + 1

    # Scroll again in case Easy Apply / job detail scrolled the list away from the footer.
    try:
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    except Exception:
        pass
    buffer(0.4)

    def try_click(el) -> bool:
        try:
            scroll_to_view(driver, el)
        except Exception:
            pass
        if pointer_click_el(el):
            return True
        try:
            driver.execute_script("arguments[0].click();", el)
            return True
        except Exception:
            return False

    relative = [
        f".//button[@aria-label='Page {next_page}']",
        f".//a[@aria-label='Page {next_page}']",
        f".//*[@role='button' and (@aria-label='Page {next_page}' or normalize-space()='{next_page}')]",
        f".//button[normalize-space()='{next_page}']",
        f".//a[normalize-space()='{next_page}']",
        f".//li[normalize-space()='{next_page}']//*[self::button or self::a or @role='button']",
        f".//li[normalize-space()='{next_page}']",
        ".//button[@aria-label='Next' and not(@disabled)]",
        ".//button[contains(@aria-label, 'Next') and not(@disabled)]",
        ".//*[@role='button' and (normalize-space()='Next' or starts-with(normalize-space(.),'Next'))]",
        ".//button[contains(normalize-space(.), 'Next') and not(@disabled)]",
        ".//a[contains(normalize-space(.), 'Next')]",
    ]
    if pagination_element is not None:
        for xp in relative:
            try:
                el = pagination_element.find_element(By.XPATH, xp)
                if try_click(el):
                    print_lg(f"\n>-> Now on Page {next_page} \n")
                    buffer(1.2)
                    return True
            except Exception:
                continue

    candidates = [
        f"//button[@aria-label='Page {next_page}']",
        f"//a[@aria-label='Page {next_page}']",
        f"//button[starts-with(@aria-label, 'Page {next_page}')]",
        f"//a[starts-with(@aria-label, 'Page {next_page}')]",
        f"//*[@role='button' and (@aria-label='Page {next_page}' or normalize-space()='{next_page}')"
        f" and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        f"//button[normalize-space()='{next_page}' and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        f"//a[normalize-space()='{next_page}' and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        f"//li[normalize-space()='{next_page}']//*[self::button or self::a or @role='button']",
        "//button[@aria-label='Next' and not(@disabled) and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        "//button[contains(@aria-label, 'Next') and not(@disabled) and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        "//a[@aria-label='Next' and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        "//*[@role='button' and (normalize-space()='Next' or starts-with(normalize-space(.),'Next'))"
        " and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
        "//a[contains(normalize-space(.), 'Next') and not(ancestor::*[contains(@class,'jobs-easy-apply') or @role='dialog'])]",
    ]
    for xp in candidates:
        try:
            el = driver.find_element(By.XPATH, xp)
            if try_click(el):
                print_lg(f"\n>-> Now on Page {next_page} \n")
                buffer(1.2)
                return True
        except Exception:
            continue

    # Last resort: LinkedIn jobs lists use start=0,25,50… — bump start and reload.
    try:
        from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

        parsed = urlparse(driver.current_url)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        try:
            cur_start = int((qs.get("start") or ["0"])[0] or 0)
        except Exception:
            cur_start = max(0, (current_page - 1) * 25)
        new_start = cur_start + 25
        qs["start"] = [str(new_start)]
        # Drop sticky currentJobId so the list reloads on the new page
        qs.pop("currentJobId", None)
        new_query = urlencode(qs, doseq=True)
        new_url = urlunparse(parsed._replace(query=new_query))
        if new_url != driver.current_url:
            print_lg(f"[runAiBot] Pagination click missed; navigating via start={new_start}")
            driver.get(new_url)
            buffer(2.0)
            print_lg(f"\n>-> Now on Page {next_page} (via URL) \n")
            return True
    except Exception as e:
        print_lg(f"[runAiBot] URL pagination fallback failed: {e!s}")

    return False


def get_job_main_details(
    job: WebElement, blacklisted_companies: set, rejected_jobs: set
) -> tuple[str, str, str, str, str, bool]:
    """
    # Function to get job main details.
    Returns a tuple of (job_id, title, company, work_location, work_style, skip)
    * job_id: Job ID
    * title: Job title
    * company: Company name
    * work_location: Work location of this job
    * work_style: Work style of this job (Remote, On-site, Hybrid)
    * skip: A boolean flag to skip this job

    Handles both new SDUI job cards and legacy occludable markup.
    """
    if is_sdui_card(job):
        job_id = card_job_id(job)
        title, company, work_location, work_style = parse_card_text(job)
        skip = False
        if company in blacklisted_companies:
            print_lg(f'Skipping "{title} | {company}" job (Blacklisted Company). Job ID: {job_id}!')
            skip = True
        elif job_id in rejected_jobs:
            print_lg(f'Skipping previously rejected "{title} | {company}" job. Job ID: {job_id}!')
            skip = True
        elif sdui_card_already_applied(job):
            skip = True
            print_lg(f'Already applied to "{title} | {company}" job. Job ID: {job_id}!')
        if not skip:
            click_card(driver, job, job_id, pause=float(click_gap))
        return (job_id, title, company, work_location, work_style, skip)

    skip = False
    job_details_button = job.find_element(
        By.TAG_NAME, "a"
    )  # job.find_element(By.CLASS_NAME, "job-card-list__title")  # Problem in India
    scroll_to_view(driver, job_details_button, True)
    job_id = job.get_dom_attribute("data-occludable-job-id")
    title = job_details_button.text
    title = title[: title.find("\n")]
    # company = job.find_element(By.CLASS_NAME, "job-card-container__primary-description").text
    # work_location = job.find_element(By.CLASS_NAME, "job-card-container__metadata-item").text
    other_details = job.find_element(By.CLASS_NAME, "artdeco-entity-lockup__subtitle").text
    index = other_details.find(" · ")
    company = other_details[:index]
    work_location = other_details[index + 3 :]
    work_style = work_location[work_location.rfind("(") + 1 : work_location.rfind(")")]
    work_location = work_location[: work_location.rfind("(")].strip()

    # Skip if previously rejected due to blacklist or already applied
    if company in blacklisted_companies:
        print_lg(f'Skipping "{title} | {company}" job (Blacklisted Company). Job ID: {job_id}!')
        skip = True
    elif job_id in rejected_jobs:
        print_lg(f'Skipping previously rejected "{title} | {company}" job. Job ID: {job_id}!')
        skip = True
    try:
        if job.find_element(By.CLASS_NAME, "job-card-container__footer-job-state").text == "Applied":
            skip = True
            print_lg(f'Already applied to "{title} | {company}" job. Job ID: {job_id}!')
    except:
        pass
    try:
        if not skip:
            job_details_button.click()
    except Exception:
        print_lg(f'Failed to click "{title} | {company}" job on details button. Job ID: {job_id}!')
        discard_job()
        job_details_button.click()  # To pass the error outside
    buffer(click_gap)
    return (job_id, title, company, work_location, work_style, skip)


# Function to check for Blacklisted words in About Company
def check_blacklist(
    rejected_jobs: set, job_id: str, company: str, blacklisted_companies: set
) -> tuple[set, set, WebElement] | ValueError:
    jobs_top_card = None
    about_company_org = None
    try:
        jobs_top_card = try_find_by_classes(
            driver,
            [
                "job-details-jobs-unified-top-card__primary-description-container",
                "job-details-jobs-unified-top-card__primary-description",
                "jobs-unified-top-card__primary-description",
                "jobs-details__main-content",
            ],
        )
        about_company_el = find_by_class(driver, "jobs-company__box")
        scroll_to_view(driver, about_company_el)
        about_company_org = about_company_el.text
    except Exception:
        # New SDUI detail pane: About the company lives under componentkey JobDetails_AboutTheCompany_<id>
        about_company_org = sdui_slot_text("JobDetails_AboutTheCompany_", job_id)
        if not about_company_org:
            # Missing About Company must NOT be treated as a blacklist hit.
            print_lg("About Company section not found; continuing without blacklist check.")
            return rejected_jobs, blacklisted_companies, jobs_top_card
        try:
            jobs_top_card = driver.find_element(
                By.XPATH,
                f"//*[@componentkey='JobDetails_AboutTheJob_{job_id}']"
                f" | //*[starts-with(@componentkey,'JobMatchRef_')]"
                f" | //*[starts-with(@componentkey,'JobDetails_')]",
            )
        except Exception:
            jobs_top_card = None

    about_company = about_company_org.lower()
    skip_checking = False
    for word in about_company_good_words:
        if word.lower() in about_company:
            print_lg(f'Found the word "{word}". So, skipped checking for blacklist words.')
            skip_checking = True
            break
    if not skip_checking:
        for word in about_company_bad_words:
            if word.lower() in about_company:
                rejected_jobs.add(job_id)
                blacklisted_companies.add(company)
                raise ValueError(f'\n"{about_company_org}"\n\nContains "{word}".')
    buffer(click_gap)
    if jobs_top_card is not None:
        try:
            scroll_to_view(driver, jobs_top_card)
        except Exception:
            pass
    return rejected_jobs, blacklisted_companies, jobs_top_card


# Function to extract years of experience required from About Job
def extract_years_of_experience(text: str) -> int:
    # Extract all patterns like '10+ years', '5 years', '3-5 years', etc.
    matches = re.findall(re_experience, text)
    if len(matches) == 0:
        print_lg(f"\n{text}\n\nCouldn't find experience requirement in About the Job!")
        return 0
    return max([int(match) for match in matches if int(match) <= 12])


def get_job_description() -> (
    tuple[str | Literal["Unknown"], int | Literal["Unknown"], bool, str | None, str | None]
):
    """
    # Job Description
    Function to extract job description from About the Job.
    ### Returns:
    - `jobDescription: str | 'Unknown'`
    - `experience_required: int | 'Unknown'`
    - `skip: bool`
    - `skipReason: str | None`
    - `skipMessage: str | None`
    """
    jobDescription = "Unknown"
    experience_required: int | str | Literal["Unknown"] = "Unknown"
    skip = False
    skipReason = None
    skipMessage = None
    try:
        ##> ------ Dheeraj Deshwal : dheeraj9811 Email:dheeraj20194@iiitd.ac.in/dheerajdeshwal9811@gmail.com - Feature ------
        found_masters = 0
        try:
            jobDescription = find_by_class(driver, "jobs-box__html-content").text
        except Exception:
            # New SDUI: description is under componentkey JobDetails_AboutTheJob_<id>
            jobDescription = sdui_slot_text("JobDetails_AboutTheJob_") or "Unknown"
            if jobDescription == "Unknown":
                raise
        jobDescriptionLow = jobDescription.lower()
        for word in bad_words:
            if word.lower() in jobDescriptionLow:
                skipMessage = f'\n{jobDescription}\n\nContains bad word "{word}". Skipping this job!\n'
                skipReason = "Found a Bad Word in About Job"
                skip = True
                break
        if (
            not skip
            and security_clearance == False
            and (
                "polygraph" in jobDescriptionLow
                or "clearance" in jobDescriptionLow
                or "secret" in jobDescriptionLow
            )
        ):
            skipMessage = f'\n{jobDescription}\n\nFound "Clearance" or "Polygraph". Skipping this job!\n'
            skipReason = "Asking for Security clearance"
            skip = True
        if not skip:
            if did_masters and "master" in jobDescriptionLow:
                print_lg(f'Found the word "master" in \n{jobDescription}')
                found_masters = 2
            experience_required = extract_years_of_experience(jobDescription)
            if current_experience > -1 and experience_required > current_experience + found_masters:
                skipMessage = f"\n{jobDescription}\n\nExperience required {experience_required} > Current Experience {current_experience + found_masters}. Skipping this job!\n"
                skipReason = "Required experience is high"
                skip = True
    except Exception:
        if jobDescription == "Unknown":
            print_lg("Unable to extract job description!")
        else:
            experience_required = "Error in extraction"
            print_lg("Unable to extract years of experience required!")
    return jobDescription, experience_required, skip, skipReason, skipMessage


# Function to upload resume
def upload_resume(modal: WebElement, resume: str) -> tuple[bool, str]:
    try:
        modal.find_element(By.NAME, "file").send_keys(os.path.abspath(resume))
        return True, os.path.basename(default_resume_path)
    except:
        return False, "Previous resume"


_QUESTIONS_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "questions.py")


def lookup_custom_answer(label: str) -> str | None:
    """Case/whitespace-insensitive lookup into `custom_question_answers` (config/questions.py)."""
    if not label:
        return None
    norm = " ".join(label.split()).strip().lower()
    for saved_label, saved_answer in custom_question_answers.items():
        if " ".join(str(saved_label).split()).strip().lower() == norm:
            return saved_answer
    return None


def save_custom_question_answer(label: str, answer: str) -> None:
    """
    Persist `custom_question_answers[label] = answer` into config/questions.py under the
    "New Questions Added" marker, so an answer learned during this run (via Groq) is
    auto-answered on every future run too. Best-effort: on any failure we just keep the
    in-memory copy (already set by the caller) for the rest of this run.
    """
    try:
        with open(_QUESTIONS_CONFIG_PATH, "r", encoding="utf-8") as fh:
            content = fh.read()

        assignment_prefix = f"custom_question_answers[{label!r}] = "
        new_line = f"{assignment_prefix}{answer!r}"
        lines = content.split("\n")

        # Already-saved answer for this exact label? Update it in place instead of duplicating.
        updated = False
        for i, existing in enumerate(lines):
            if existing.strip().startswith(assignment_prefix):
                lines[i] = new_line
                updated = True
                break

        if not updated:
            # `custom_question_answers = { }` must stay a valid (empty) dict literal — new
            # entries are separate `custom_question_answers[key] = value` statements added
            # right after its closing brace, not new lines *inside* the `{ }`.
            dict_open_idx = next(
                (i for i, existing in enumerate(lines) if existing.strip() == "custom_question_answers = {"),
                None,
            )
            insert_at = None
            if dict_open_idx is not None:
                for j in range(dict_open_idx + 1, len(lines)):
                    if lines[j].strip() == "}":
                        insert_at = j + 1
                        break
            if insert_at is not None:
                lines.insert(insert_at, new_line)
            else:
                # Dict declaration not found (edited away?) — append a standalone
                # assignment at the end rather than losing the answer.
                lines.append(new_line)

        with open(_QUESTIONS_CONFIG_PATH, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
    except Exception as e:
        print_lg(f"[runAiBot] Could not persist answer to config/questions.py: {e!s}")


def ask_user_for_answer(label_org: str, question_type: str, options: list[str] | None = None) -> str | None:
    """
    When a question isn't covered in config/questions.py, get an answer from Groq
    using profile/prior answers + resume tools — no UI pause. Saves it the same way as
    the old manual pop-up so future runs auto-fill. Returns None on failure so the existing
    AI/random fallback path still runs.
    """
    try:
        from modules.ai.groqNewQuestion import groq_answer_new_question

        answer = groq_answer_new_question(label_org, question_type=question_type, options=options)
    except Exception as e:
        print_lg(f"[runAiBot] Could not get Groq answer for new question: {e!s}")
        return None

    if not answer or not str(answer).strip():
        return None
    answer = str(answer).strip()

    custom_question_answers[label_org] = answer
    save_custom_question_answer(label_org, answer)
    print_lg(f'[runAiBot] AI-saved answer for "{label_org}": "{answer}"')
    return answer


def fuzzy_select(select_widget: "Select", options_text: list[str], desired: str) -> str | None:
    """Best-effort select of `desired` in a <select>. Returns the option text actually
    selected, or None if nothing reasonably matches any available option."""
    if not desired:
        return None
    try:
        select_widget.select_by_visible_text(desired)
        return desired
    except Exception:
        pass
    phrases = [desired, desired.lower(), desired.upper(), "".join(c for c in desired if c.isalnum())]
    for phrase in phrases:
        if not phrase:
            continue
        for option in options_text:
            if phrase.lower() in option.lower() or option.lower() in phrase.lower():
                try:
                    select_widget.select_by_visible_text(option)
                    return option
                except Exception:
                    continue
    return None


# Function to answer common questions for Easy Apply
def answer_common_questions(label: str, answer: str) -> str:
    if "sponsorship" in label or "visa" in label:
        answer = require_visa
    return answer


# Function to answer the questions for Easy Apply
def answer_questions(
    modal: WebElement, questions_list: set, work_location: str, job_description: str | None = None
) -> set:
    # Get all questions from the page (legacy + a few SDUI-tolerant fallbacks)
    all_questions = []
    try:
        all_questions = modal.find_elements(By.XPATH, ".//div[@data-test-form-element]")
    except Exception:
        all_questions = []
    if not all_questions:
        for xp in (
            ".//div[contains(@class,'jobs-easy-apply-form-element')]",
            ".//div[@data-test-text-entity-list-form-component]",
            ".//div[@data-test-single-line-text-form-component]",
            ".//div[@data-test-multiline-text-form-component]",
            ".//fieldset",
        ):
            try:
                found = modal.find_elements(By.XPATH, xp)
            except Exception:
                found = []
            if found:
                all_questions = found
                break
    # all_questions = modal.find_elements(By.CLASS_NAME, "jobs-easy-apply-form-element")
    # all_list_questions = modal.find_elements(By.XPATH, ".//div[@data-test-text-entity-list-form-component]")
    # all_single_line_questions = modal.find_elements(By.XPATH, ".//div[@data-test-single-line-text-form-component]")
    # all_questions = all_questions + all_list_questions + all_single_line_questions

    for Question in all_questions:
        do_actions = False
        # Check if it's a select Question
        select = try_xp(Question, ".//select", False)
        if select:
            label_org = "Unknown"
            try:
                label = Question.find_element(By.TAG_NAME, "label")
                label_org = label.find_element(By.TAG_NAME, "span").text
            except:
                pass
            answer = "Yes"
            label = label_org.lower()
            select = Select(select)
            selected_option = select.first_selected_option.text
            optionsText = []
            options = '"List of phone country codes"'
            if label != "phone country code":
                optionsText = [option.text for option in select.options]
                options = "".join([f' "{option}",' for option in optionsText])
            prev_answer = selected_option
            if overwrite_previous_answers or selected_option == "Select an option":
                ##> ------ WINDY_WINDWARD Email:karthik.sarode23@gmail.com - Added fuzzy logic to answer location based questions ------
                if "email" in label or "phone" in label:
                    answer = prev_answer
                elif "gender" in label or "sex" in label:
                    answer = gender
                elif "disability" in label:
                    answer = disability_status
                elif "proficiency" in label:
                    answer = "Professional"
                # Add location handling
                elif any(loc_word in label for loc_word in ["location", "city", "state", "country"]):
                    if "country" in label:
                        answer = country
                    elif "state" in label:
                        answer = state
                    elif "city" in label:
                        answer = current_city if current_city else work_location
                    else:
                        answer = work_location
                else:
                    answer = answer_common_questions(label, answer)
                try:
                    select.select_by_visible_text(answer)
                except NoSuchElementException:
                    # Define similar phrases for common answers
                    possible_answer_phrases = []
                    if answer == "Decline":
                        possible_answer_phrases = [
                            "Decline",
                            "not wish",
                            "don't wish",
                            "Prefer not",
                            "not want",
                        ]
                    elif "yes" in answer.lower():
                        possible_answer_phrases = ["Yes", "Agree", "I do", "I have"]
                    elif "no" in answer.lower():
                        possible_answer_phrases = ["No", "Disagree", "I don't", "I do not"]
                    else:
                        # Try partial matching for any answer
                        possible_answer_phrases = [answer]
                        # Add lowercase and uppercase variants
                        possible_answer_phrases.append(answer.lower())
                        possible_answer_phrases.append(answer.upper())
                        # Try without special characters
                        possible_answer_phrases.append("".join(c for c in answer if c.isalnum()))
                    ##<
                    foundOption = False
                    for phrase in possible_answer_phrases:
                        for option in optionsText:
                            # Check if phrase is in option or option is in phrase (bidirectional matching)
                            if phrase.lower() in option.lower() or option.lower() in phrase.lower():
                                select.select_by_visible_text(option)
                                answer = option
                                foundOption = True
                                break
                    if not foundOption:
                        learned_answer = lookup_custom_answer(label_org)
                        if learned_answer is None and pause_at_failed_question:
                            learned_answer = ask_user_for_answer(label_org, "select", options=optionsText)
                        if learned_answer is not None:
                            matched_option = fuzzy_select(select, optionsText, learned_answer)
                            if matched_option is not None:
                                answer = matched_option
                                foundOption = True
                    if not foundOption:
                        # TODO: Use AI to answer the question need to be implemented logic to extract the options for the question
                        print_lg(
                            f'Failed to find an option with text "{answer}" for question labelled "{label_org}", answering randomly!'
                        )
                        select.select_by_index(randint(1, len(select.options) - 1))
                        answer = select.first_selected_option.text
                        randomly_answered_questions.add((f"{label_org} [ {options} ]", "select"))
            questions_list.add((f"{label_org} [ {options} ]", answer, "select", prev_answer))
            continue

        # Check if it's a radio Question
        radio = try_xp(
            Question, './/fieldset[@data-test-form-builder-radio-button-form-component="true"]', False
        )
        if radio:
            prev_answer = None
            label = try_xp(
                radio, ".//span[@data-test-form-builder-radio-button-form-component__title]", False
            )
            try:
                label = find_by_class(label, "visually-hidden", 2.0)
            except:
                pass
            label_org = label.text if label else "Unknown"
            label_org_raw = label_org  # clean question text, before the "[ opt1, opt2, ... ]" suffix below
            answer = "Yes"
            label = label_org.lower()

            label_org += " [ "
            options = radio.find_elements(By.TAG_NAME, "input")
            options_labels = []

            for option in options:
                id = option.get_attribute("id")
                option_label = try_xp(radio, f'.//label[@for="{id}"]', False)
                options_labels.append(
                    f'"{option_label.text if option_label else "Unknown"}"<{option.get_attribute("value")}>'
                )  # Saving option as "label <value>"
                if option.is_selected():
                    prev_answer = options_labels[-1]
                label_org += f" {options_labels[-1]},"

            if overwrite_previous_answers or prev_answer is None:
                if "citizenship" in label or "employment eligibility" in label:
                    answer = us_citizenship
                elif "veteran" in label or "protected" in label:
                    answer = veteran_status
                elif "disability" in label or "handicapped" in label:
                    answer = disability_status
                else:
                    answer = answer_common_questions(label, answer)
                foundOption = try_xp(radio, f".//label[normalize-space()='{answer}']", False)
                if foundOption:
                    actions.move_to_element(foundOption).click().perform()
                else:
                    learned_answer = lookup_custom_answer(label_org_raw)
                    if learned_answer is None and pause_at_failed_question:
                        learned_answer = ask_user_for_answer(label_org_raw, "radio", options=options_labels)
                    if learned_answer:
                        for i, option_label in enumerate(options_labels):
                            if (
                                learned_answer.lower() in option_label.lower()
                                or option_label.lower() in learned_answer.lower()
                            ):
                                foundOption = options[i]
                                answer = option_label
                                actions.move_to_element(foundOption).click().perform()
                                break
                if not foundOption:
                    possible_answer_phrases = (
                        ["Decline", "not wish", "don't wish", "Prefer not", "not want"]
                        if answer == "Decline"
                        else [answer]
                    )
                    ele = options[0]
                    answer = options_labels[0]
                    for phrase in possible_answer_phrases:
                        for i, option_label in enumerate(options_labels):
                            if phrase in option_label:
                                foundOption = options[i]
                                ele = foundOption
                                answer = (
                                    f"Decline ({option_label})"
                                    if len(possible_answer_phrases) > 1
                                    else option_label
                                )
                                break
                        if foundOption:
                            break
                    # if answer == 'Decline':
                    #     answer = options_labels[0]
                    #     for phrase in ["Prefer not", "not want", "not wish"]:
                    #         foundOption = try_xp(radio, f".//label[normalize-space()='{phrase}']", False)
                    #         if foundOption:
                    #             answer = f'Decline ({phrase})'
                    #             ele = foundOption
                    #             break
                    actions.move_to_element(ele).click().perform()
                    if not foundOption:
                        randomly_answered_questions.add((f"{label_org} ]", "radio"))
            else:
                answer = prev_answer
            questions_list.add((label_org + " ]", answer, "radio", prev_answer))
            continue

        # Check if it's a text question
        text = try_xp(Question, ".//input[@type='text']", False)
        if text:
            do_actions = False
            label = try_xp(Question, ".//label[@for]", False)
            try:
                label = label.find_element(By.CLASS_NAME, "visually-hidden")
            except:
                pass
            label_org = label.text if label else "Unknown"
            answer = ""  # years_of_experience
            label = label_org.lower()

            prev_answer = text.get_attribute("value")
            if not prev_answer or overwrite_previous_answers:
                if "experience" in label or "years" in label:
                    answer = years_of_experience
                elif "phone" in label or "mobile" in label:
                    answer = phone_number
                elif "street" in label:
                    answer = street
                elif "city" in label or "location" in label or "address" in label:
                    answer = current_city if current_city else work_location
                    do_actions = True
                elif "signature" in label:
                    answer = full_name  # 'signature' in label or 'legal name' in label or 'your name' in label or 'full name' in label: answer = full_name     # What if question is 'name of the city or university you attend, name of referral etc?'
                elif "name" in label:
                    if "full" in label:
                        answer = full_name
                    elif "first" in label and "last" not in label:
                        answer = first_name
                    elif "middle" in label and "last" not in label:
                        answer = middle_name
                    elif "last" in label and "first" not in label:
                        answer = last_name
                    elif "employer" in label:
                        answer = recent_employer
                    else:
                        answer = full_name
                elif "notice" in label:
                    if "month" in label:
                        answer = notice_period_months
                    elif "week" in label:
                        answer = notice_period_weeks
                    else:
                        answer = notice_period
                elif "salary" in label or "compensation" in label or "ctc" in label or "pay" in label:
                    if "current" in label or "present" in label:
                        if "month" in label:
                            answer = current_ctc_monthly
                        elif "lakh" in label:
                            answer = current_ctc_lakhs
                        else:
                            answer = current_ctc
                    else:
                        if "month" in label:
                            answer = desired_salary_monthly
                        elif "lakh" in label:
                            answer = desired_salary_lakhs
                        else:
                            answer = desired_salary
                elif "linkedin" in label:
                    answer = linkedIn
                elif "website" in label or "blog" in label or "portfolio" in label or "link" in label:
                    answer = website
                elif "scale of 1-10" in label:
                    answer = confidence_level
                elif "headline" in label:
                    answer = linkedin_headline
                elif (
                    ("hear" in label or "come across" in label)
                    and "this" in label
                    and ("job" in label or "position" in label)
                ):
                    answer = website or linkedIn or ""
                elif "state" in label or "province" in label:
                    answer = state
                elif "zip" in label or "postal" in label or "code" in label:
                    answer = zipcode
                elif "country" in label:
                    answer = country
                else:
                    answer = answer_common_questions(label, answer)
                ##> ------ Yang Li : MARKYangL - Feature ------
                if answer == "":
                    learned_answer = lookup_custom_answer(label_org)
                    if learned_answer is None and pause_at_failed_question:
                        learned_answer = ask_user_for_answer(label_org, "text")
                    if learned_answer is not None:
                        answer = learned_answer
                        print_lg(f'[runAiBot] Using saved answer for "{label_org}": "{answer}"')
                    elif use_AI and aiClient:
                        try:
                            if ai_provider.lower() == "openai":
                                answer = ai_answer_question(
                                    aiClient,
                                    label_org,
                                    question_type="text",
                                    job_description=job_description,
                                    user_information_all=user_information_all,
                                )
                            elif ai_provider.lower() == "deepseek":
                                answer = deepseek_answer_question(
                                    aiClient,
                                    label_org,
                                    options=None,
                                    question_type="text",
                                    job_description=job_description,
                                    about_company=None,
                                    user_information_all=user_information_all,
                                )
                            elif ai_provider.lower() == "gemini":
                                answer = gemini_answer_question(
                                    aiClient,
                                    label_org,
                                    options=None,
                                    question_type="text",
                                    job_description=job_description,
                                    about_company=None,
                                    user_information_all=user_information_all,
                                )
                            else:
                                randomly_answered_questions.add((label_org, "text"))
                                answer = years_of_experience
                            if answer and isinstance(answer, str) and len(answer) > 0:
                                print_lg(
                                    f'AI Answered received for question "{label_org}" \nhere is answer: "{answer}"'
                                )
                            else:
                                randomly_answered_questions.add((label_org, "text"))
                                answer = years_of_experience
                        except Exception as e:
                            print_lg("Failed to get AI answer!", e)
                            randomly_answered_questions.add((label_org, "text"))
                            answer = years_of_experience
                    else:
                        randomly_answered_questions.add((label_org, "text"))
                        answer = years_of_experience
                ##<
                text.clear()
                text.send_keys(answer)
                if do_actions:
                    sleep(2)
                    actions.send_keys(Keys.ARROW_DOWN)
                    actions.send_keys(Keys.ENTER).perform()
            questions_list.add((label, text.get_attribute("value"), "text", prev_answer))
            continue

        # Check if it's a textarea question
        text_area = try_xp(Question, ".//textarea", False)
        if text_area:
            label = try_xp(Question, ".//label[@for]", False)
            label_org = label.text if label else "Unknown"
            label = label_org.lower()
            answer = ""
            prev_answer = text_area.get_attribute("value")
            if not prev_answer or overwrite_previous_answers:
                if "summary" in label:
                    answer = linkedin_summary
                elif "cover" in label:
                    answer = cover_letter
                if answer == "":
                    ##> ------ Yang Li : MARKYangL - Feature ------
                    learned_answer = lookup_custom_answer(label_org)
                    if learned_answer is None and pause_at_failed_question:
                        learned_answer = ask_user_for_answer(label_org, "textarea")
                    if learned_answer is not None:
                        answer = learned_answer
                        print_lg(f'[runAiBot] Using saved answer for "{label_org}"')
                    elif use_AI and aiClient:
                        try:
                            if ai_provider.lower() == "openai":
                                answer = ai_answer_question(
                                    aiClient,
                                    label_org,
                                    question_type="textarea",
                                    job_description=job_description,
                                    user_information_all=user_information_all,
                                )
                            elif ai_provider.lower() == "deepseek":
                                answer = deepseek_answer_question(
                                    aiClient,
                                    label_org,
                                    options=None,
                                    question_type="textarea",
                                    job_description=job_description,
                                    about_company=None,
                                    user_information_all=user_information_all,
                                )
                            elif ai_provider.lower() == "gemini":
                                answer = gemini_answer_question(
                                    aiClient,
                                    label_org,
                                    options=None,
                                    question_type="textarea",
                                    job_description=job_description,
                                    about_company=None,
                                    user_information_all=user_information_all,
                                )
                            else:
                                randomly_answered_questions.add((label_org, "textarea"))
                                answer = ""
                            if answer and isinstance(answer, str) and len(answer) > 0:
                                print_lg(
                                    f'AI Answered received for question "{label_org}" \nhere is answer: "{answer}"'
                                )
                            else:
                                randomly_answered_questions.add((label_org, "textarea"))
                                answer = ""
                        except Exception as e:
                            print_lg("Failed to get AI answer!", e)
                            randomly_answered_questions.add((label_org, "textarea"))
                            answer = ""
                    else:
                        randomly_answered_questions.add((label_org, "textarea"))
            text_area.clear()
            text_area.send_keys(answer)
            questions_list.add((label, text_area.get_attribute("value"), "textarea", prev_answer))
            ##<
            continue

        # Check if it's a checkbox question
        checkbox = try_xp(Question, ".//input[@type='checkbox']", False)
        if checkbox:
            label = try_xp(Question, ".//span[@class='visually-hidden']", False)
            label_org = label.text if label else "Unknown"
            label = label_org.lower()
            answer = try_xp(
                Question, ".//label[@for]", False
            )  # Sometimes multiple checkboxes are given for 1 question, Not accounted for that yet
            answer = answer.text if answer else "Unknown"
            prev_answer = checkbox.is_selected()
            checked = prev_answer
            if not prev_answer:
                try:
                    actions.move_to_element(checkbox).click().perform()
                    checked = True
                except Exception as e:
                    print_lg("Checkbox click failed!", e)
                    pass
            questions_list.add((f"{label} ([X] {answer})", checked, "checkbox", prev_answer))
            continue

    # Select todays date
    try_xp(driver, "//button[contains(@aria-label, 'This is today')]")

    # Collect important skills
    # if 'do you have' in label and 'experience' in label and ' in ' in label -> Get word (skill) after ' in ' from label
    # if 'how many years of experience do you have in ' in label -> Get word (skill) after ' in '

    return questions_list


def external_apply(
    pagination_element: WebElement,
    job_id: str,
    job_link: str,
    resume: str,
    date_listed,
    application_link: str,
    screenshot_name: str,
) -> tuple[bool, str, int]:
    """
    Function to open new tab and save external job application links
    """
    global tabs_count, dailyEasyApplyLimitReached
    if easy_apply_only:
        try:
            if check_and_handle_easy_apply_daily_limit():
                if pagination_element != None:
                    return True, application_link, tabs_count
            # Legacy inline feedback message (older LinkedIn UI)
            elif (
                "exceeded the daily application limit"
                in driver.find_element(By.CLASS_NAME, "artdeco-inline-feedback__message").text
            ):
                dailyEasyApplyLimitReached = True
        except Exception:
            pass
        print_lg("Easy apply failed I guess!")
        if pagination_element != None:
            return True, application_link, tabs_count
    try:
        if not click_external_apply_button():
            raise TimeoutException("External Apply button not found")
        wait_span_click(driver, "Continue", 1, True, False)
        windows = driver.window_handles
        tabs_count = len(windows)
        driver.switch_to.window(windows[-1])
        application_link = driver.current_url
        print_lg('Got the external application link "{}"'.format(application_link))
        if close_tabs and driver.current_window_handle != linkedIn_tab:
            driver.close()
        driver.switch_to.window(linkedIn_tab)
        return False, application_link, tabs_count
    except Exception as e:
        print_lg("Failed to apply!")
        failed_job(
            job_id,
            job_link,
            resume,
            date_listed,
            "Probably didn't find Apply button or unable to switch tabs.",
            e,
            application_link,
            screenshot_name,
        )
        global failed_count
        failed_count += 1
        return True, application_link, tabs_count


def follow_company(modal: WebDriver = driver) -> None:
    """
    Function to follow or un-follow easy applied companies based om `follow_companies`
    """
    try:
        follow_checkbox_input = try_xp(
            modal, ".//input[@id='follow-company-checkbox' and @type='checkbox']", False
        )
        if follow_checkbox_input and follow_checkbox_input.is_selected() != follow_companies:
            try_xp(modal, ".//label[@for='follow-company-checkbox']")
    except Exception as e:
        print_lg("Failed to update follow companies checkbox!", e)


# < Failed attempts logging
def failed_job(
    job_id: str,
    job_link: str,
    resume: str,
    date_listed,
    error: str,
    exception: Exception,
    application_link: str,
    screenshot_name: str,
) -> None:
    """
    Function to update failed jobs list in excel
    """
    try:
        with open(failed_file_name, "a", newline="", encoding="utf-8") as file:
            fieldnames = [
                "Job ID",
                "Job Link",
                "Resume Tried",
                "Date listed",
                "Date Tried",
                "Assumed Reason",
                "Stack Trace",
                "External Job link",
                "Screenshot Name",
            ]
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            if file.tell() == 0:
                writer.writeheader()
            writer.writerow(
                {
                    "Job ID": truncate_for_csv(job_id),
                    "Job Link": truncate_for_csv(job_link),
                    "Resume Tried": truncate_for_csv(resume),
                    "Date listed": truncate_for_csv(date_listed),
                    "Date Tried": datetime.now(),
                    "Assumed Reason": truncate_for_csv(error),
                    "Stack Trace": truncate_for_csv(exception),
                    "External Job link": truncate_for_csv(application_link),
                    "Screenshot Name": truncate_for_csv(screenshot_name),
                }
            )
            file.close()
    except Exception as e:
        print_lg("Failed to update failed jobs list!", e)
        pyautogui.alert(
            "Failed to update the excel of failed jobs!\nProbably because of 1 of the following reasons:\n1. The file is currently open or in use by another program\n2. Permission denied to write to the file\n3. Failed to find the file",
            "Failed Logging",
        )


def screenshot(driver: WebDriver, job_id: str, failedAt: str) -> str:
    """
    Function to to take screenshot for debugging
    - Returns screenshot name as String
    """
    screenshot_name = "{} - {} - {}.png".format(job_id, failedAt, str(datetime.now()))
    path = logs_folder_path + "/screenshots/" + screenshot_name.replace(":", ".")
    # special_chars = {'*', '"', '\\', '<', '>', ':', '|', '?'}
    # for char in special_chars:  path = path.replace(char, '-')
    driver.save_screenshot(path.replace("//", "/"))
    return screenshot_name


# >


def submitted_jobs(
    job_id: str,
    title: str,
    company: str,
    work_location: str,
    work_style: str,
    description: str,
    experience_required: int | Literal["Unknown", "Error in extraction"],
    skills: list[str] | Literal["In Development"],
    hr_name: str | Literal["Unknown"],
    hr_link: str | Literal["Unknown"],
    resume: str,
    reposted: bool,
    date_listed: datetime | Literal["Unknown"],
    date_applied: datetime | Literal["Pending"],
    job_link: str,
    application_link: str,
    questions_list: set | None,
    connect_request: Literal["In Development"],
) -> None:
    """Append one successful application to CSV + Excel (automated; no manual sync)."""
    try:
        from modules.applied_history_excel import APPLIED_FIELDNAMES, record_applied_job

        row = {
            "Job ID": truncate_for_csv(job_id),
            "Title": truncate_for_csv(title),
            "Company": truncate_for_csv(company),
            "Work Location": truncate_for_csv(work_location),
            "Work Style": truncate_for_csv(work_style),
            "About Job": truncate_for_csv(description),
            "Experience required": truncate_for_csv(experience_required),
            "Skills required": truncate_for_csv(skills),
            "HR Name": truncate_for_csv(hr_name),
            "HR Link": truncate_for_csv(hr_link),
            "Resume": truncate_for_csv(resume),
            "Re-posted": truncate_for_csv(reposted),
            "Date Posted": truncate_for_csv(date_listed),
            "Date Applied": truncate_for_csv(date_applied),
            "Job Link": truncate_for_csv(job_link),
            "External Job link": truncate_for_csv(application_link),
            "Questions Found": truncate_for_csv(questions_list),
            "Connect Request": truncate_for_csv(connect_request),
        }
        record_applied_job(file_name, row, APPLIED_FIELDNAMES)
    except Exception as e:
        print_lg("Failed to update submitted jobs list!", e)
        pyautogui.alert(
            "Failed to update the excel of applied jobs!\nProbably because of 1 of the following reasons:\n1. The file is currently open or in use by another program\n2. Permission denied to write to the file\n3. Failed to find the file",
            "Failed Logging",
        )


# Function to discard the job application / close leftover Easy Apply overlay
def discard_job() -> None:
    safe_default_content()
    try:
        actions.send_keys(Keys.ESCAPE).perform()
    except Exception:
        pass
    buffer(0.35)
    # Try Discard / dismiss in main doc and common apply iframes
    for _ in range(2):
        if wait_span_click(driver, "Discard", 1):
            buffer(0.4)
            safe_default_content()
            return
        try:
            for xp in (
                "//button[contains(@aria-label,'Dismiss')]",
                "//button[contains(@aria-label,'Close')]",
                "//button[contains(@class,'artdeco-modal__dismiss')]",
                "//*[@data-test-modal-close-btn]",
            ):
                els = driver.find_elements(By.XPATH, xp)
                for el in els:
                    try:
                        if el.is_displayed() and pointer_click_el(el):
                            buffer(0.4)
                            safe_default_content()
                            return
                    except Exception:
                        continue
        except Exception:
            pass
        # Same overlay can render in a shadow-DOM "interop" host or bridge iframe
        # (see modules/easy_apply_flow.py) where plain main-document XPath can't see it.
        if close_easy_apply_overlay(driver, gap=0.35):
            return
        try:
            actions.send_keys(Keys.ESCAPE).perform()
        except Exception:
            pass
        buffer(0.25)
    safe_default_content()


# Function to apply to jobs
def apply_to_jobs(search_terms: list[str]) -> None:
    applied_jobs = get_applied_job_ids()
    rejected_jobs = set()
    blacklisted_companies = set()
    global current_city, failed_count, skip_count, easy_applied_count, external_jobs_count, tabs_count, pause_before_submit, pause_at_failed_question, useNewResume
    current_city = current_city.strip()

    if randomize_search_order:
        shuffle(search_terms)
    for searchTerm in search_terms:
        navigate_to_job_search(searchTerm)

        current_count = 0
        try:
            while current_count < switch_number:
                # Wait until job listings are loaded (legacy + SDUI selectors)
                job_listings = wait_for_job_cards(timeout=25.0, poll=0.8)
                if not job_listings:
                    diagnose_missing_job_list()
                    print_lg("[runAiBot] Stopping this search term.")
                    break

                pagination_element, current_page = get_page_info()

                # Find all job listings in current page
                buffer(3)
                job_listings = dedupe_job_cards(driver.find_elements(By.XPATH, _JOB_CARD_XPATH))

                for job in job_listings:
                    if keep_screen_awake:
                        pyautogui.press("shiftright")
                    if current_count >= switch_number:
                        break
                    print_lg("\n-@-\n")

                    job_id, title, company, work_location, work_style, skip = get_job_main_details(
                        job, blacklisted_companies, rejected_jobs
                    )

                    if skip:
                        continue
                    # Redundant fail safe check for applied jobs!
                    try:
                        already = job_id in applied_jobs
                        if not already:
                            # Short probe only — do not burn 2s per job on missing legacy class
                            already = bool(
                                driver.find_elements(By.CLASS_NAME, "jobs-s-apply__application-link")
                            )
                        if already:
                            print_lg(f'Already applied to "{title} | {company}" job. Job ID: {job_id}!')
                            continue
                        print_lg(f'Trying to Apply to "{title} | {company}" job. Job ID: {job_id}')
                    except Exception:
                        print_lg(f'Trying to Apply to "{title} | {company}" job. Job ID: {job_id}')

                    job_link = "https://www.linkedin.com/jobs/view/" + job_id
                    application_link = "Easy Applied"
                    date_applied = "Pending"
                    hr_link = "Unknown"
                    hr_name = "Unknown"
                    connect_request = "In Development"  # Still in development
                    date_listed = "Unknown"
                    skills = "Needs an AI"  # Still in development
                    resume = "Pending"
                    reposted = False
                    questions_list = None
                    screenshot_name = "Not Available"
                    jobs_top_card = None

                    try:
                        rejected_jobs, blacklisted_companies, jobs_top_card = check_blacklist(
                            rejected_jobs, job_id, company, blacklisted_companies
                        )
                    except ValueError as e:
                        # Only treat real blacklist hits as skips (message contains the matched word context).
                        msg = str(e)
                        if 'Contains "' in msg or "Contains '" in msg:
                            print_lg(e, "Skipping this job!\n")
                            failed_job(
                                job_id,
                                job_link,
                                resume,
                                date_listed,
                                "Found Blacklisted words in About Company",
                                e,
                                "Skipped",
                                screenshot_name,
                            )
                            skip_count += 1
                            continue
                        print_lg("About Company lookup issue (not a blacklist hit); continuing.", e)
                    except Exception:
                        print_lg("Failed to scroll to About Company!")

                    # Hiring Manager info
                    try:
                        hr_name, hr_link = extract_hr_from_current_job_page(driver, wait_seconds=2)
                        if hr_name == "Unknown" and hr_link == "Unknown":
                            print_lg(f'HR info was not given for "{title}" with Job ID: {job_id}!')
                    except Exception:
                        print_lg(f'HR info was not given for "{title}" with Job ID: {job_id}!')

                    # Calculation of date posted
                    try:
                        time_posted_text = None
                        if jobs_top_card is not None:
                            try:
                                time_posted_text = jobs_top_card.find_element(
                                    By.XPATH, './/span[contains(normalize-space(), " ago")]'
                                ).text
                            except Exception:
                                time_posted_text = None
                        if not time_posted_text:
                            # SDUI cards often include "X ago" in the card/detail text.
                            try:
                                time_posted_text = driver.find_element(
                                    By.XPATH, '//*[contains(normalize-space(.)," ago")][1]'
                                ).text
                            except Exception:
                                time_posted_text = None
                        if time_posted_text:
                            print("Time Posted: " + time_posted_text)
                            if time_posted_text.__contains__("Reposted"):
                                reposted = True
                                time_posted_text = time_posted_text.replace("Reposted", "")
                            date_listed = calculate_date_posted(time_posted_text.strip())
                    except Exception as e:
                        print_lg("Failed to calculate the date posted!", e)

                    description, experience_required, skip, reason, message = get_job_description()
                    if skip:
                        print_lg(message)
                        failed_job(
                            job_id, job_link, resume, date_listed, reason, message, "Skipped", screenshot_name
                        )
                        rejected_jobs.add(job_id)
                        skip_count += 1
                        continue

                    if use_AI and description != "Unknown":
                        ##> ------ Yang Li : MARKYangL - Feature ------
                        try:
                            if ai_provider.lower() == "openai":
                                skills = ai_extract_skills(aiClient, description)
                            elif ai_provider.lower() == "deepseek":
                                skills = deepseek_extract_skills(aiClient, description)
                            elif ai_provider.lower() == "gemini":
                                skills = gemini_extract_skills(aiClient, description)
                            else:
                                skills = "In Development"
                            print_lg(f"Extracted skills using {ai_provider} AI")
                        except Exception as e:
                            print_lg("Failed to extract skills:", e)
                            skills = "Error extracting skills"
                        ##<

                    uploaded = False
                    # Case 1: Easy Apply (full modal flow stays in iframe/shadow context)
                    easy_ok = False
                    try:
                        easy_ok, date_applied, resume, questions_list, uploaded = complete_easy_apply(
                            job_id, work_location, description
                        )
                    except Exception as e:
                        print_lg("Failed to Easy apply!")
                        critical_error_log("Somewhere in Easy Apply process", e)
                        if check_and_handle_easy_apply_daily_limit() or dailyEasyApplyLimitReached:
                            print_lg(
                                "\n###############  Daily application limit for Easy Apply is reached!  ###############\n"
                            )
                            return
                        failed_job(
                            job_id,
                            job_link,
                            resume,
                            date_listed,
                            "Problem in Easy Applying",
                            e,
                            application_link,
                            screenshot_name,
                        )
                        failed_count += 1
                        safe_default_content()
                        discard_job()
                        continue

                    if not easy_ok:
                        if dailyEasyApplyLimitReached or check_and_handle_easy_apply_daily_limit():
                            print_lg(
                                "\n###############  Daily application limit for Easy Apply is reached!  ###############\n"
                            )
                            return
                        # Case 2: Apply externally (no Easy Apply control, or click missed)
                        skip, application_link, tabs_count = external_apply(
                            pagination_element,
                            job_id,
                            job_link,
                            resume,
                            date_listed,
                            application_link,
                            screenshot_name,
                        )
                        if dailyEasyApplyLimitReached:
                            print_lg(
                                "\n###############  Daily application limit for Easy Apply is reached!  ###############\n"
                            )
                            return
                        if skip:
                            continue
                    else:
                        application_link = "Easy Applied"

                    submitted_jobs(
                        job_id,
                        title,
                        company,
                        work_location,
                        work_style,
                        description,
                        experience_required,
                        skills,
                        hr_name,
                        hr_link,
                        resume,
                        reposted,
                        date_listed,
                        date_applied,
                        job_link,
                        application_link,
                        questions_list,
                        connect_request,
                    )
                    if uploaded:
                        useNewResume = False

                    print_lg(f'Successfully saved "{title} | {company}" job. Job ID: {job_id} info')
                    current_count += 1
                    if application_link == "Easy Applied":
                        easy_applied_count += 1
                    else:
                        external_jobs_count += 1
                    applied_jobs.add(job_id)
                    buffer(application_gap)

                # Switching to next page (re-query DOM; LinkedIn refreshes the list while applying)
                if not go_to_next_jobs_page(current_page):
                    print_lg(
                        "Couldn't find next page control (Page N / Next), probably at the end page of results!"
                    )
                    break

        except (NoSuchWindowException, WebDriverException) as e:
            print_lg("Browser window closed or session is invalid. Ending application process.", e)
            raise e  # Re-raise to be caught by main
        except Exception as e:
            print_lg("Failed to find Job listings!")
            critical_error_log("In Applier", e)
            try:
                print_lg(driver.page_source, pretty=True)
            except Exception as page_source_error:
                print_lg(f"Failed to get page source, browser might have crashed. {page_source_error}")


def run(total_runs: int) -> int:
    if dailyEasyApplyLimitReached:
        return total_runs
    print_lg(
        "\n########################################################################################################################\n"
    )
    print_lg(f"Date and Time: {datetime.now()}")
    print_lg(f"Cycle number: {total_runs}")
    print_lg(f"Currently looking for jobs posted within '{date_posted}' and sorting them by '{sort_by}'")
    apply_to_jobs(search_terms)
    print_lg(
        "########################################################################################################################\n"
    )
    if not dailyEasyApplyLimitReached:
        print_lg("Sleeping for 10 min...")
        sleep(300)
        print_lg("Few more min... Gonna start with in next 5 min...")
        sleep(300)
    buffer(3)
    return total_runs + 1


chatGPT_tab = False
linkedIn_tab = False


def main() -> None:
    total_runs = 1
    try:
        global linkedIn_tab, tabs_count, useNewResume, aiClient
        alert_title = "Error Occurred. Closing Browser!"
        validate_config()

        if not os.path.exists(default_resume_path):
            pyautogui.alert(
                text='Your default resume "{}" is missing! Please update it\'s folder path "default_resume_path" in config.py\n\nOR\n\nAdd a resume with exact name and path (check for spelling mistakes including cases).\n\n\nFor now the bot will continue using your previous upload from LinkedIn!'.format(
                    default_resume_path
                ),
                title="Missing Resume",
                button="OK",
            )
            useNewResume = False

        # Login to LinkedIn
        tabs_count = len(driver.window_handles)
        driver.get("https://www.linkedin.com/login")
        if not is_logged_in_LN():
            login_LN()

        linkedIn_tab = driver.current_window_handle

        if use_AI:
            if ai_provider == "openai":
                aiClient = ai_create_openai_client()
            ##> ------ Yang Li : MARKYangL - Feature ------
            # Create DeepSeek client
            elif ai_provider == "deepseek":
                aiClient = deepseek_create_client()
            elif ai_provider == "gemini":
                aiClient = gemini_create_client()
            ##<

            try:
                about_company_for_ai = " ".join(
                    [word for word in (first_name + " " + last_name).split() if len(word) > 3]
                )
                print_lg(f"Extracted about company info for AI: '{about_company_for_ai}'")
            except Exception as e:
                print_lg("Failed to extract about company info!", e)

        # Start applying to jobs
        driver.switch_to.window(linkedIn_tab)
        total_runs = run(total_runs)
        while run_non_stop:
            if cycle_date_posted:
                date_options = ["Any time", "Past month", "Past week", "Past 24 hours"]
                global date_posted
                date_posted = (
                    date_options[
                        (
                            date_options.index(date_posted) + 1
                            if date_options.index(date_posted) + 1 > len(date_options)
                            else -1
                        )
                    ]
                    if stop_date_cycle_at_24hr
                    else date_options[
                        (
                            0
                            if date_options.index(date_posted) + 1 >= len(date_options)
                            else date_options.index(date_posted) + 1
                        )
                    ]
                )
            if alternate_sortby:
                global sort_by
                sort_by = "Most recent" if sort_by == "Most relevant" else "Most relevant"
                total_runs = run(total_runs)
                sort_by = "Most recent" if sort_by == "Most relevant" else "Most relevant"
            total_runs = run(total_runs)
            if dailyEasyApplyLimitReached:
                break

    except (NoSuchWindowException, WebDriverException) as e:
        print_lg("Browser window closed or session is invalid. Exiting.", e)
    except Exception as e:
        critical_error_log("In Applier Main", e)
        pyautogui.alert(e, alert_title)
    finally:
        # Always rebuild Excel from CSV at end of run so .xlsx stays current
        # even if Excel was locked during individual appends.
        try:
            from modules.applied_history_excel import sync_xlsx_from_csv

            sync_xlsx_from_csv(file_name)
        except Exception as sync_err:
            print_lg(f"[runAiBot] End-of-run Excel sync skipped: {sync_err!s}")

        summary = "Total runs: {}\nJobs Easy Applied: {}\nExternal job links collected: {}\nTotal applied or collected: {}\nFailed jobs: {}\nIrrelevant jobs skipped: {}\n".format(
            total_runs,
            easy_applied_count,
            external_jobs_count,
            easy_applied_count + external_jobs_count,
            failed_count,
            skip_count,
        )
        print_lg(summary)
        print_lg("\n\nTotal runs:                     {}".format(total_runs))
        print_lg("Jobs Easy Applied:              {}".format(easy_applied_count))
        print_lg("External job links collected:   {}".format(external_jobs_count))
        print_lg("                              ----------")
        print_lg("Total applied or collected:     {}".format(easy_applied_count + external_jobs_count))
        print_lg("\nFailed jobs:                    {}".format(failed_count))
        print_lg("Irrelevant jobs skipped:        {}\n".format(skip_count))
        if randomly_answered_questions:
            print_lg(
                "\n\nQuestions randomly answered:\n  {}  \n\n".format(
                    ";\n".join(str(question) for question in randomly_answered_questions)
                )
            )
        quotes = choice(
            [
                "Never quit. You're one step closer than before.",
                "All the best with your future interviews, you've got this.",
                "Keep up with the progress. You got this.",
                "If you're tired, learn to take rest but never give up.",
                "Success is not final, failure is not fatal, It is the courage to continue that counts. - Winston Churchill (Not a sponsor)",
                "Believe in yourself and all that you are. Know that there is something inside you that is greater than any obstacle. - Christian D. Larson (Not a sponsor)",
                "Every job is a self-portrait of the person who does it. Autograph your work with excellence. - Jessica Guidobono (Not a sponsor)",
                "The only way to do great work is to love what you do. If you haven't found it yet, keep looking. Don't settle. - Steve Jobs (Not a sponsor)",
                "Opportunities don't happen, you create them. - Chris Grosser (Not a sponsor)",
                "The road to success and the road to failure are almost exactly the same. The difference is perseverance. - Colin R. Davis (Not a sponsor)",
                "Obstacles are those frightful things you see when you take your eyes off your goal. - Henry Ford (Not a sponsor)",
                "The only limit to our realization of tomorrow will be our doubts of today. - Franklin D. Roosevelt (Not a sponsor)",
            ]
        )
        timeSaved = (easy_applied_count * 80) + (external_jobs_count * 20) + (skip_count * 10)
        timeSavedMsg = ""
        if timeSaved > 0:
            timeSaved += 60
            timeSavedMsg = (
                f"In this run, you saved approximately {round(timeSaved / 60)} minutes ({timeSaved} seconds)."
            )
        msg = f"{quotes}\n\n\n"
        if timeSavedMsg:
            msg += f"{timeSavedMsg}\n\n\n"
        msg += f"Summary:\n{summary}\n\n\nBest regards\n"
        pyautogui.alert(msg, "Exiting..")
        print_lg(msg, "Closing the browser...")
        if tabs_count >= 10:
            msg = "NOTE: IF YOU HAVE MORE THAN 10 TABS OPENED, PLEASE CLOSE OR BOOKMARK THEM!\n\nOr it's highly likely that application will just open browser and not do anything next time!"
            pyautogui.alert(msg, "Info")
            print_lg("\n" + msg)
        ##> ------ Yang Li : MARKYangL - Feature ------
        if use_AI and aiClient:
            try:
                if ai_provider.lower() == "openai":
                    ai_close_openai_client(aiClient)
                elif ai_provider.lower() == "deepseek":
                    ai_close_openai_client(aiClient)
                elif ai_provider.lower() == "gemini":
                    pass  # Gemini client does not need to be closed
                print_lg(f"Closed {ai_provider} AI client.")
            except Exception as e:
                print_lg("Failed to close AI client:", e)
        ##<
        try:
            if driver:
                driver.quit()
        except WebDriverException as e:
            print_lg("Browser already closed.", e)
        except Exception as e:
            critical_error_log("When quitting...", e)


if __name__ == "__main__":
    main()
