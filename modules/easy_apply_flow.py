"""
Robust Easy Apply modal location for LinkedIn's newer SDUI ("interop") UI.

Only used by runAiBot.py's Easy Apply flow. Not imported by hrAiBot.py or any
HR-only module — safe to change without touching the HR bot.

Background
----------
LinkedIn used to render the Easy Apply modal directly into the main document
(``div.jobs-easy-apply-modal``). On many accounts it now renders it in one of two
other places instead:

1. An **open shadow root** attached to a host element such as
   ``<div id="interop-outlet" data-testid="interop-shadowdom">``, or
2. A same-origin "bridge" ``<iframe data-testid="interop-iframe">`` whose ``src``
   stays on a static ``/preload/?_bprMode=vanilla`` URL forever, while LinkedIn's
   own JS injects the real modal markup into that iframe's document after load.

The previous Easy Apply code treated any iframe whose `src` looked like a
"preload" URL as an empty shell and skipped it outright — which silently skipped
the exact iframe the modal actually renders into, so the bot would click
"Easy Apply" successfully and then time out waiting for a modal that was open
the whole time, just somewhere Selenium's plain `find_elements` couldn't see.

This module finds the real modal root wherever LinkedIn put it and hands back a
normal Selenium search context (a `WebElement`, or a Selenium 4 `ShadowRoot`-backed
element) so the rest of the Easy Apply flow (answer_questions, upload_resume,
Next/Review/Submit clicks) keeps working completely unmodified.
"""

from __future__ import annotations

import time

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement

from modules.helpers import buffer, print_lg

# Shadow-DOM hosts LinkedIn's SDUI ("interop") layer may attach modal content to.
_SHADOW_HOST_SELECTORS = (
    '[data-testid="interop-shadowdom"]',
    "#interop-outlet",
)

# Same-origin bridge iframe(s) that keep a static "preload" src while their
# document contents are populated dynamically by LinkedIn's own JS.
_BRIDGE_IFRAME_SELECTORS = ('iframe[data-testid="interop-iframe"]',)

# Third-party ad/analytics iframes are never worth switching into; skip by src hint
# purely for speed (unlike the old code, we do NOT skip LinkedIn's own bridge iframe).
_SKIP_IFRAME_SRC_HINTS = (
    "doubleclick.net",
    "demdex.net",
    "googlesyndication",
    "google.com/pagead",
    "adsafeprotected",
    "adnxs.com",
    "google.com/ads",
)

_MAIN_DOC_MODAL_XPATHS = (
    "//div[contains(@class,'jobs-easy-apply-modal')]",
    "//div[@data-test-modal-id='easy-apply-modal']",
    "//div[contains(@class,'easy-apply-modal')]",
    "//div[contains(@class,'jobs-easy-apply-content')]/ancestor::div[contains(@class,'artdeco-modal')][1]",
    "//div[@role='dialog' and (.//*[@data-test-form-element] or .//input[@type='text'] or .//select)]",
)

_SCOPED_MODAL_XPATHS = (
    "//div[contains(@class,'jobs-easy-apply-modal')]",
    "//div[@data-test-modal-id='easy-apply-modal']",
    "//div[contains(@class,'easy-apply-modal')]",
    "//*[@data-test-form-element]/ancestor::div[@role='dialog'][1]",
    "//*[@data-test-form-element]/ancestor::form[1]",
    "//form[.//*[@data-test-form-element] and .//button]",
    "//div[@role='dialog' and .//*[@data-test-form-element]]",
)

# CSS-only equivalents of the two lists above, for use against a Selenium 4 `ShadowRoot`
# object specifically. Selenium/ChromeDriver's "find element from shadow root" endpoint
# reliably supports only By.CSS_SELECTOR — By.XPATH against a bare ShadowRoot silently
# raises and gets swallowed by our try/except, so it looks like "nothing found" even when
# the modal is sitting right there (confirmed via modules/easy_apply_flow.diagnose()).
# XPath is fine again once we have a real WebElement (i.e. everything AFTER this first hop).
_SHADOW_MODAL_CSS = (
    ".jobs-easy-apply-modal",
    "[data-test-modal-id='easy-apply-modal']",
    "[class*='easy-apply-modal']",
    "form",
    "[role='dialog']",
)


def looks_like_easy_apply_root(root) -> bool:
    """True if `root` looks like a real Easy Apply modal/form (not an empty shell)."""
    try:
        if root.find_elements(
            By.CSS_SELECTOR,
            ".jobs-easy-apply-modal, [class*='easy-apply-modal'], [data-test-modal-id*='easy-apply'], "
            "[data-test-form-element], .jobs-easy-apply-content",
        ):
            return True
        has_input = bool(root.find_elements(By.CSS_SELECTOR, "input, select, textarea, input[type='file']"))
        has_nav = False
        for label in ("Next", "Review", "Submit", "Continue"):
            if root.find_elements(
                By.XPATH,
                f".//button[contains(@aria-label,'{label}') or .//span[normalize-space()='{label}'] or normalize-space()='{label}']",
            ):
                has_nav = True
                break
        return has_input and has_nav
    except Exception:
        return False


def first_match(root, xp_list) -> WebElement | None:
    for xp in xp_list:
        try:
            for el in root.find_elements(By.XPATH, xp):
                try:
                    if not el.is_displayed():
                        continue
                except Exception:
                    pass
                if looks_like_easy_apply_root(el):
                    return el
                try:
                    cls = (el.get_attribute("class") or "") + (el.get_attribute("data-test-modal-id") or "")
                    if "easy-apply" in cls.lower():
                        return el
                except Exception:
                    pass
        except Exception:
            continue
    return None


def first_match_in_shadow(shadow, css_list) -> WebElement | None:
    """Same idea as `first_match`, but only ever queries the ShadowRoot with CSS_SELECTOR
    (see `_SHADOW_MODAL_CSS` docstring for why). Once we have a real WebElement candidate,
    `looks_like_easy_apply_root` is free to use XPath on it — that restriction doesn't apply."""
    for css in css_list:
        try:
            candidates = shadow.find_elements(By.CSS_SELECTOR, css)
        except Exception:
            continue
        for el in candidates:
            try:
                if not el.is_displayed():
                    continue
            except Exception:
                pass
            if looks_like_easy_apply_root(el):
                return el
    return None


def search_shadow_hosts(search_root) -> WebElement | None:
    """Check known SDUI shadow-DOM hosts (within the current frame) for a modal root."""
    for sel in _SHADOW_HOST_SELECTORS:
        try:
            hosts = search_root.find_elements(By.CSS_SELECTOR, sel)
        except Exception:
            hosts = []
        for host in hosts:
            try:
                shadow = host.shadow_root
            except Exception:
                shadow = None
            if shadow is None:
                continue
            hit = first_match_in_shadow(shadow, _SHADOW_MODAL_CSS)
            if hit is not None:
                return hit
    return None


def iter_candidate_iframes(driver: WebDriver):
    """Yield iframe WebElements worth switching into — LinkedIn's bridge iframe first."""
    seen = set()
    for sel in _BRIDGE_IFRAME_SELECTORS:
        try:
            for ifr in driver.find_elements(By.CSS_SELECTOR, sel):
                seen.add(ifr.id)
                yield ifr
        except Exception:
            continue
    try:
        others = driver.find_elements(By.CSS_SELECTOR, "iframe")
    except Exception:
        others = []
    for ifr in others:
        try:
            if ifr.id in seen:
                continue
        except Exception:
            pass
        try:
            src = (ifr.get_attribute("src") or "").lower()
        except Exception:
            src = ""
        if any(hint in src for hint in _SKIP_IFRAME_SRC_HINTS):
            continue
        yield ifr


def find_easy_apply_modal(driver: WebDriver, timeout: float = 18.0) -> WebElement | None:
    """
    Locate the real Easy Apply modal/form root, wherever LinkedIn rendered it:
    the main document, an open shadow root (e.g. ``[data-testid="interop-shadowdom"]``),
    or a same-origin bridge iframe (e.g. ``iframe[data-testid="interop-iframe"]``) whose
    `src` stays on a static preload URL while its contents are injected by JS.

    On success, returns the modal `WebElement`. If the hit lives inside an iframe, the
    driver is LEFT switched into that iframe's context — the caller must eventually call
    `driver.switch_to.default_content()`. Returns `None` on timeout (driver is restored
    to the main document before returning).
    """
    deadline = time.time() + max(3.0, timeout)

    while time.time() < deadline:
        try:
            driver.switch_to.default_content()
        except Exception:
            pass

        hit = first_match(driver, _MAIN_DOC_MODAL_XPATHS)
        if hit is not None:
            print_lg("[easy_apply_flow] Easy Apply modal found in main document.")
            return hit

        hit = search_shadow_hosts(driver)
        if hit is not None:
            print_lg("[easy_apply_flow] Easy Apply modal found in a shadow-DOM host.")
            return hit

        for ifr in iter_candidate_iframes(driver):
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(ifr)
            except Exception:
                continue

            hit = first_match(driver, _SCOPED_MODAL_XPATHS)
            if hit is not None:
                print_lg("[easy_apply_flow] Easy Apply modal found in bridge iframe.")
                return hit

            # A bridge iframe's own document can also host a nested shadow-DOM modal.
            hit = search_shadow_hosts(driver)
            if hit is not None:
                print_lg("[easy_apply_flow] Easy Apply modal found in a shadow-DOM host inside an iframe.")
                return hit

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        buffer(0.4)

    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    return None


def refresh_easy_apply_modal(driver: WebDriver, timeout: float = 6.0) -> WebElement | None:
    """Short re-find used after a Next/Review click, or to recover from a stale reference."""
    return find_easy_apply_modal(driver, timeout=timeout)


_DISMISS_XPATHS = (
    ".//span[normalize-space(.)='Discard']/ancestor::button[1]",
    ".//button[contains(@aria-label,'Dismiss')]",
    ".//button[contains(@aria-label,'Close')]",
    ".//button[contains(@class,'artdeco-modal__dismiss')]",
    ".//*[@data-test-modal-close-btn]",
)

# CSS-only candidate set + Python-side text/aria-label filtering, for the ShadowRoot-level
# hop (same By.CSS_SELECTOR-only limitation as `_SHADOW_MODAL_CSS` above).
_DISMISS_CSS = "button, [role='button'], a, [data-test-modal-close-btn]"
_DISMISS_WORDS = ("discard", "dismiss", "close")


def click_el(el) -> bool:
    try:
        el.click()
        return True
    except Exception:
        try:
            el.parent.execute_script("arguments[0].click();", el)
            return True
        except Exception:
            return False


def click_first(root, xpaths) -> bool:
    for xp in xpaths:
        try:
            els = root.find_elements(By.XPATH, xp)
        except Exception:
            continue
        for el in els:
            try:
                if not el.is_displayed():
                    continue
            except Exception:
                pass
            if click_el(el):
                return True
    return False


def click_first_in_shadow(shadow, words) -> bool:
    try:
        candidates = shadow.find_elements(By.CSS_SELECTOR, _DISMISS_CSS)
    except Exception:
        return False
    for el in candidates:
        try:
            if not el.is_displayed():
                continue
        except Exception:
            pass
        try:
            blob = f"{el.get_attribute('aria-label') or ''} {el.text or ''}".strip().lower()
        except Exception:
            blob = ""
        if not blob or not any(w in blob for w in words):
            try:
                if not el.get_attribute("data-test-modal-close-btn"):
                    continue
            except Exception:
                continue
        if click_el(el):
            return True
    return False


def click_in_shadow_hosts(driver: WebDriver, words=_DISMISS_WORDS) -> bool:
    for sel in _SHADOW_HOST_SELECTORS:
        try:
            hosts = driver.find_elements(By.CSS_SELECTOR, sel)
        except Exception:
            hosts = []
        for host in hosts:
            try:
                shadow = host.shadow_root
            except Exception:
                shadow = None
            if shadow is None:
                continue
            if click_first_in_shadow(shadow, words):
                return True
    return False


_DIAGNOSE_JS = r"""
function countIn(root, sel){
  try { return root.querySelectorAll(sel).length; } catch(e){ return -1; }
}
var report = {url: location.href, hosts: [], iframe: null};
document.querySelectorAll('[data-testid="interop-shadowdom"], #interop-outlet').forEach(function(h){
  var hasShadow = !!h.shadowRoot;
  var info = {sel: h.tagName + (h.id ? ('#' + h.id) : ''), hasShadowRoot: hasShadow};
  if (hasShadow) {
    info.childElementCount = h.shadowRoot.childElementCount;
    info.innerHTMLLen = (h.shadowRoot.innerHTML || '').length;
    info.dialogs = countIn(h.shadowRoot, '[role="dialog"]');
    info.inputs = countIn(h.shadowRoot, 'input,select,textarea');
    info.buttons = countIn(h.shadowRoot, 'button');
  }
  report.hosts.push(info);
});
var ifr = document.querySelector('iframe[data-testid="interop-iframe"]');
if (ifr) {
  var info = {src: ifr.src};
  try {
    var doc = ifr.contentDocument;
    info.accessible = !!doc;
    if (doc) {
      info.title = doc.title;
      info.bodyChildElementCount = doc.body ? doc.body.childElementCount : -1;
      info.bodyInnerHTMLLen = doc.body ? (doc.body.innerHTML || '').length : -1;
      info.dialogs = countIn(doc, '[role="dialog"]');
      info.inputs = countIn(doc, 'input,select,textarea');
    }
  } catch (e) {
    info.error = String(e);
  }
  report.iframe = info;
}
return report;
"""


def diagnose(driver: WebDriver) -> dict:
    """
    Best-effort, shadow-DOM/iframe-aware snapshot of whether SDUI "interop" hosts have
    any content at the moment Easy Apply appears stuck. Unlike `driver.page_source`
    (which cannot see into shadow roots at all), this reads shadowRoot/contentDocument
    directly, so it can tell us whether a modal genuinely never rendered anywhere versus
    whether it rendered somewhere our modal-finder still isn't matching.
    """
    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    try:
        return driver.execute_script(_DIAGNOSE_JS) or {}
    except Exception as e:
        return {"error": str(e)}


def close_easy_apply_overlay(driver: WebDriver, gap: float = 0.35) -> bool:
    """
    Best-effort close of a leftover Easy Apply modal/confirmation, wherever it lives
    (main document, shadow-DOM host, or same-origin bridge iframe). Returns True if a
    Discard/Dismiss/Close control was actually clicked. Caller still owns sending
    Escape / retrying — this only adds shadow-DOM/iframe coverage the plain
    main-document search cannot reach.
    """
    try:
        driver.switch_to.default_content()
    except Exception:
        pass

    if click_in_shadow_hosts(driver):
        buffer(gap)
        return True

    for ifr in iter_candidate_iframes(driver):
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(ifr)
        except Exception:
            continue
        if click_first(driver, _DISMISS_XPATHS) or click_in_shadow_hosts(driver):
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            buffer(gap)
            return True

    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    return False
