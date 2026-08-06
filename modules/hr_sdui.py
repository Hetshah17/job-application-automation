"""
Helpers for LinkedIn's new SDUI (Server-Driven UI) jobs experience.

The classic /jobs/search/ markup (li[data-occludable-job-id], hirer-card__hirer-information,
artdeco-* modals) has been replaced on newer accounts with obfuscated, hashed CSS classes.
Stable hooks that remain are the `componentkey` attributes, e.g.:
    - job card:            <div role="button" componentkey="job-card-component-ref-<JOB_ID>">
    - reach-out section:   <div componentkey="JobDetailsPeopleWhoCanHelpSlot_<JOB_ID>">
    - about-the-job slot:  <div componentkey="JobDetails_AboutTheJob_<JOB_ID>">
    - job-match slot:      <div componentkey="JobMatchRef_<JOB_ID>">

This module reads/clicks those. Used by hrAiBot and runAiBot.
"""

from __future__ import annotations

import os
import re
import time
from urllib.parse import urlparse, urlunparse

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from modules.clickers_and_finders import scroll_to_view
from modules.helpers import buffer, print_lg

_CARD_PREFIX = "job-card-component-ref-"
# Prefer the outer clickable card; LinkedIn renders a duplicate inner node per job.
SDUI_CARD_XPATH = f"//div[starts-with(@componentkey,'{_CARD_PREFIX}') and @role='button']"
SDUI_CARD_XPATH_FALLBACK = f"//div[starts-with(@componentkey,'{_CARD_PREFIX}')]"
_PEOPLE_SLOT_PREFIX = "JobDetailsPeopleWhoCanHelpSlot_"

# Card text lines that are metadata, not title/company/location.
_CARD_NOISE = re.compile(
    r"(alumni work here|\bago\b|^posted\b|promoted|easy apply|actively (recruiting|hiring)"
    r"|be an early applicant|applicant|viewed|verified job|reviewed|^save[d]?$|response managed"
    r"|your profile matches|see how you compare|·|^selected$)",
    re.IGNORECASE,
)
_SELECTED_PREFIX = re.compile(r"^Selected,\s*", re.IGNORECASE)


def normalize_card_line(line: str) -> str:
    """Strip LinkedIn card chrome: "Selected, …", "(Verified job)", etc."""
    s = (line or "").strip()
    s = re.sub(r"\s*\(Verified job\)\s*", "", s, flags=re.IGNORECASE).strip()
    s = _SELECTED_PREFIX.sub("", s).strip()
    return s


def is_sdui_card(job: WebElement) -> bool:
    """True if `job` is a new-SDUI job card (has componentkey="job-card-component-ref-...")."""
    try:
        ck = job.get_attribute("componentkey") or ""
    except Exception:
        ck = ""
    return ck.startswith(_CARD_PREFIX)


def card_job_id(job: WebElement) -> str:
    try:
        ck = job.get_attribute("componentkey") or ""
    except Exception:
        ck = ""
    return ck[len(_CARD_PREFIX) :].strip() if ck.startswith(_CARD_PREFIX) else ""


def dedupe_job_cards(cards: list[WebElement]) -> list[WebElement]:
    """
    LinkedIn SDUI renders two DOM nodes per job (outer role="button" + inner wrapper).
    Keep one card per job id, preferring the clickable role="button" element.
    """
    by_id: dict[str, WebElement] = {}
    for card in cards:
        jid = card_job_id(card) if is_sdui_card(card) else ""
        if not jid:
            try:
                jid = (card.get_dom_attribute("data-occludable-job-id") or "").strip()
            except Exception:
                jid = ""
        if not jid:
            continue
        prev = by_id.get(jid)
        if prev is None:
            by_id[jid] = card
            continue
        try:
            if is_sdui_card(card) and (card.get_attribute("role") or "") == "button":
                by_id[jid] = card
        except Exception:
            pass
    return list(by_id.values())


def normalize_profile_url(href: str | None) -> str:
    if not href:
        return ""
    href = href.strip()
    if "/in/" not in href:
        return href
    parsed = urlparse(href)
    path = parsed.path.split("?", 1)[0].rstrip("/")
    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))


def current_job_id(driver: WebDriver) -> str:
    """Read currentJobId=<id> from the page URL (set when a card is selected)."""
    try:
        m = re.search(r"currentJobId=(\d+)", driver.current_url or "")
        return m.group(1) if m else ""
    except Exception:
        return ""


def parse_card_text(job: WebElement) -> tuple[str, str, str, str]:
    """
    Best-effort parse of a card's visible text into (title, company, location, work_style).
    SDUI cards render (in order): title, company, location "(WorkStyle)", then metadata lines.
    """
    try:
        scroll_to_view(driver=job.parent, element=job, top=True)
    except Exception:
        pass
    try:
        raw = job.text or ""
    except Exception:
        raw = ""

    clean: list[str] = []
    for line in raw.splitlines():
        s = normalize_card_line(line)
        if not s or _CARD_NOISE.search(s):
            continue
        if clean and clean[-1].lower() == s.lower():
            continue
        clean.append(s)

    title = clean[0] if len(clean) > 0 else "Unknown"
    # After clicking a card, LinkedIn often repeats the job title before the company name.
    company_idx = 1
    if len(clean) > 2 and clean[1].lower() == clean[0].lower():
        company_idx = 2
    company = clean[company_idx] if len(clean) > company_idx else "Unknown"
    location_idx = company_idx + 1
    location = clean[location_idx] if len(clean) > location_idx else ""
    work_style = ""
    m = re.search(r"\(([^)]+)\)\s*$", location)
    if m:
        work_style = m.group(1).strip()
        location = location[: m.start()].strip()
    return title, company, location, work_style


def click_card(driver: WebDriver, job: WebElement, job_id: str, pause: float = 0.6) -> None:
    """Select a job card (a role="button" div) and wait for its detail pane to render."""
    try:
        scroll_to_view(driver, job, top=True)
    except Exception:
        pass
    try:
        job.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", job)
        except Exception as e:
            print_lg(f"[hrAiBot] Could not click SDUI card {job_id}: {e!s}")
    buffer(max(0.2, float(pause)))
    wait_detail(driver, job_id, timeout=max(4.0, float(pause) * 6))


def wait_detail(driver: WebDriver, job_id: str, timeout: float = 8.0) -> bool:
    """Wait until the detail pane for `job_id` is present (about-the-job / people / job-match slot)."""
    if not job_id:
        return False
    xp = (
        f"//*[@componentkey='JobDetails_AboutTheJob_{job_id}']"
        f" | //*[@componentkey='{_PEOPLE_SLOT_PREFIX}{job_id}']"
        f" | //*[@componentkey='JobMatchRef_{job_id}']"
    )
    try:
        WebDriverWait(driver, timeout).until(EC.presence_of_element_located((By.XPATH, xp)))
        return True
    except Exception:
        return False


def people_slot(driver: WebDriver, job_id: str = ""):
    """Return the currently rendered "People you can reach out to" slot element, or None."""
    xps = []
    if job_id:
        xps.append(f"//*[@componentkey='{_PEOPLE_SLOT_PREFIX}{job_id}']")
    xps.append(f"//*[starts-with(@componentkey,'{_PEOPLE_SLOT_PREFIX}')]")
    for xp in xps:
        try:
            els = driver.find_elements(By.XPATH, xp)
            for el in els:
                try:
                    if el.is_displayed():
                        return el
                except Exception:
                    return el
        except Exception:
            continue
    return None


def profile_pairs_in(root, exclude_links: set[str] | None = None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    skip = {u for u in (exclude_links or set()) if u}
    try:
        anchors = root.find_elements(By.XPATH, ".//a[contains(@href,'/in/')]")
    except Exception:
        anchors = []
    for a in anchors:
        href = a.get_attribute("href") or ""
        if "/in/" not in href or re.search(r"/in/company\b", href):
            continue
        clean = normalize_profile_url(href)
        if not clean or clean in seen or clean in skip:
            continue
        name = (a.text or "").strip().split("\n")[0].strip()
        if not name or len(name) < 2:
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
        seen.add(clean)
        pairs.append((name, clean))
    return pairs


def extract_hr(driver: WebDriver, job_id: str = "", wait_seconds: float = 4.0) -> tuple[str, str]:
    """
    HR / hiring contact from the SDUI detail pane ("Meet the hiring team" person).
    Returns (name, link); ("Unknown", "Unknown") if not found.
    """
    if not job_id:
        job_id = current_job_id(driver)
    wait_detail(driver, job_id, timeout=wait_seconds)
    slot = people_slot(driver, job_id)
    if slot is None:
        return "Unknown", "Unknown"
    pairs = profile_pairs_in(slot)
    if pairs:
        name, link = pairs[0]
        return (name or "Unknown"), (link or "Unknown")
    return "Unknown", "Unknown"


def click_show_all_in_slot(slot, driver: WebDriver, gap: float) -> bool:
    """
    Click the School-alumni "Show all" anchor in the reach-out slot.
    SDUI renders this as an <a> (not a button); the click must land on that anchor.
    """
    xps = (
        ".//p[contains(normalize-space(.),'School alumni')]/following::a[.//span[normalize-space()='Show all']][1]",
        ".//p[contains(normalize-space(.),'School alumni')]/following::a[contains(.,'Show all')][1]",
        ".//a[.//span[normalize-space()='Show all']]",
    )
    for xp in xps:
        try:
            for anchor in slot.find_elements(By.XPATH, xp):
                try:
                    if not anchor.is_displayed():
                        continue
                except Exception:
                    pass
                scroll_to_view(driver, anchor)
                buffer(gap)
                for click in (
                    lambda: anchor.click(),
                    lambda: ActionChains(driver).move_to_element(anchor).pause(0.08).click().perform(),
                    lambda: driver.execute_script(
                        "var a=arguments[0];"
                        "a.scrollIntoView({block:'center'});"
                        "a.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,view:window}));",
                        anchor,
                    ),
                ):
                    try:
                        click()
                        return True
                    except Exception:
                        continue
        except Exception:
            continue
    return False


def close_overlay(driver: WebDriver, gap: float) -> None:
    try:
        if driver.execute_script(_CLOSE_MODAL_JS):
            buffer(gap)
            return
    except Exception:
        pass
    for xp in (
        "//div[@role='dialog']//button[contains(@aria-label, 'Dismiss')]",
        "//div[@role='dialog']//button[contains(@aria-label, 'Close')]",
        "//button[contains(@class,'artdeco-modal__dismiss')]",
    ):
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


# JS that recurses into shadow roots + LinkedIn's interop iframe (where SDUI modals render).
_DEEP_HELPERS_JS = r"""
function __roots(){
  var roots=[document];
  var host=document.querySelector('[data-testid="interop-shadowdom"]');
  if(host && host.shadowRoot) roots.push(host.shadowRoot);
  var ifr=document.querySelector('iframe[data-testid="interop-iframe"]');
  if(ifr){ try{ if(ifr.contentDocument) roots.push(ifr.contentDocument); }catch(e){} }
  return roots;
}
function __parent(el){
  if(!el) return null;
  if(el.parentElement) return el.parentElement;
  try{
    var root=el.getRootNode();
    if(root && root.host) return root.host;
  }catch(e){}
  return null;
}
function __deepAll(sel){
  var out=[];
  function walk(root, depth){
    if(!root || depth>30) return;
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
function __norm(h){
  if(!h) return "";
  try{ var u=new URL(h, location.origin); h=u.origin+u.pathname; }catch(e){}
  return h.replace(/\/+$/,"");
}
function __inAlumniModal(el){
  var node=el;
  for(var u=0;u<35 && node;u++){
    var txt=(node.innerText||node.textContent||'').toLowerCase();
    if(txt.indexOf('in your network')>=0 && txt.indexOf('school alumni')>=0) return true;
    node=__parent(node);
  }
  return false;
}
function __modalStrictOpen(){
  var hs=__deepAll('h1,h2,h3');
  for(var i=0;i<hs.length;i++){
    var t=(hs[i].innerText||hs[i].textContent||'').trim().toLowerCase();
    if(t!=='in your network') continue;
    if(__inAlumniModal(hs[i])) return true;
  }
  return false;
}
"""

_MODAL_OPEN_JS = _DEEP_HELPERS_JS + r"""
return __modalStrictOpen();
"""

_MODAL_COLLECT_JS = _DEEP_HELPERS_JS + r"""
if(!__modalStrictOpen()) return [];
var skip={};
(arguments[0]||[]).forEach(function(u){ if(u) skip[u]=true; });
var seen={}; var res=[];
var noise={connect:1,message:1,follow:1,'show all':1,dismiss:1,close:1,cancel:1};

function add(name, href){
  if(!href || href.indexOf('/in/')<0 || href.indexOf('/in/company')>=0) return;
  var clean=__norm(href);
  if(!clean || seen[clean] || skip[clean]) return;
  name=(name||'').trim().replace(/\s*[·•]\s*\d+(?:st|nd|rd|th).*$/i,'').trim();
  if(!name || name.length<2 || noise[name.toLowerCase()]) return;
  seen[clean]=true;
  res.push([name, clean]);
}

// 1) Profile anchors anywhere inside the alumni modal (deep DOM + interop iframe).
var anchors=__deepAll('a[href*="/in/"],[href*="/in/"]');
for(var i=0;i<anchors.length;i++){
  var a=anchors[i];
  if(!__inAlumniModal(a)) continue;
  var href=a.href||a.getAttribute('href')||'';
  var name=(a.innerText||a.textContent||'').trim().split('\n')[0].trim();
  add(name, href);
}

// 2) Row scan: each Connect / Message / Follow row → name + nearest /in/ link.
var btns=__deepAll('button');
for(var b=0;b<btns.length;b++){
  var btn=btns[b];
  var lbl=(btn.innerText||btn.textContent||'').trim().toLowerCase();
  if(lbl!=='connect' && lbl!=='message' && lbl!=='follow') continue;
  if(!__inAlumniModal(btn)) continue;
  var row=btn;
  for(var u=0;u<14;u++){
    row=__parent(row);
    if(!row) break;
    var rtxt=(row.innerText||row.textContent||'');
    if(rtxt.length>30) break;
  }
  if(!row) continue;
  var linkEl=null;
  var linkEls=row.querySelectorAll ? row.querySelectorAll('a[href*="/in/"],[href*="/in/"]') : [];
  for(var le=0;le<linkEls.length;le++){
    var h=linkEls[le].href||linkEls[le].getAttribute('href')||'';
    if(h.indexOf('/in/')>=0 && h.indexOf('/in/company')<0){ linkEl=linkEls[le]; break; }
  }
  if(!linkEl){
    // search upward for a profile link
    var p=row;
    for(var up=0;up<8 && p;up++){
      var ups=p.querySelectorAll ? p.querySelectorAll('a[href*="/in/"],[href*="/in/"]') : [];
      for(var ux=0;ux<ups.length;ux++){
        var h2=ups[ux].href||ups[ux].getAttribute('href')||'';
        if(h2.indexOf('/in/')>=0 && h2.indexOf('/in/company')<0){ linkEl=ups[ux]; break; }
      }
      if(linkEl) break;
      p=__parent(p);
    }
  }
  if(!linkEl) continue;
  var href=linkEl.href||linkEl.getAttribute('href')||'';
  var name=(linkEl.innerText||linkEl.textContent||'').trim().split('\n')[0].trim();
  if(!name || noise[name.toLowerCase()]){
    var lines=(row.innerText||row.textContent||'').split('\n').map(function(x){return x.trim();}).filter(Boolean);
  for(var li=0;li<lines.length;li++){
      if(noise[lines[li].toLowerCase()]) continue;
      if(/^\d/.test(lines[li])) continue;
      if(lines[li].length>2 && lines[li].length<80){ name=lines[li].replace(/\s*[·•].*$/,'').trim(); break; }
    }
  }
  add(name, href);
}
return res;
"""

_CLOSE_MODAL_JS = _DEEP_HELPERS_JS + r"""
var hs=__deepAll('h1,h2,h3');
for(var i=0;i<hs.length;i++){
  var t=(hs[i].innerText||hs[i].textContent||'').toLowerCase();
  if(t.indexOf('in your network')<0) continue;
  var dialog=hs[i].closest('[role="dialog"]') || hs[i].parentElement;
  if(!dialog) continue;
  var btns=dialog.querySelectorAll('button');
  for(var j=0;j<btns.length;j++){
    var al=(btns[j].getAttribute('aria-label')||'').toLowerCase();
    var txt=(btns[j].innerText||btns[j].textContent||'').trim().toLowerCase();
    if(al.indexOf('close')>=0||al.indexOf('dismiss')>=0||txt==='×'||txt==='x'){
      try{ btns[j].click(); return true; }catch(e){}
    }
  }
}
return false;
"""

_NOISE_NAMES = frozenset(
    {
        "connect",
        "message",
        "follow",
        "show all",
        "dismiss",
        "close",
        "cancel",
        "×",
        "x",
    }
)


def alumni_modal_visible(driver: WebDriver) -> bool:
    try:
        return bool(driver.execute_script(_MODAL_OPEN_JS))
    except Exception:
        return False


def collect_alumni_from_modal(driver: WebDriver, exclude_links: set[str]) -> list[tuple[str, str]]:
    """Read (name, /in/ url) pairs from the open "In your network" modal (interop iframe / shadow DOM)."""
    pairs: list[tuple[str, str]] = []
    for attempt in range(8):
        try:
            raw = driver.execute_script(_MODAL_COLLECT_JS, list(exclude_links)) or []
        except Exception:
            raw = []
        pairs = []
        for row in raw:
            if not row or len(row) < 2:
                continue
            name = str(row[0]).strip()
            url = normalize_profile_url(str(row[1]))
            if not url or name.lower() in _NOISE_NAMES:
                continue
            pairs.append((name, url))
        if pairs:
            return pairs
        buffer(0.55)
    return pairs


def open_alumni_modal(slot, driver: WebDriver, gap: float) -> bool:
    """Click "Show all" and wait until the "In your network" alumni modal is visible."""
    if not click_show_all_in_slot(slot, driver, gap):
        return False
    deadline = time.time() + 22.0
    while time.time() < deadline:
        if alumni_modal_visible(driver):
            buffer(max(0.8, gap * 2.5))  # let interop iframe finish rendering rows
            return True
        buffer(0.4)
    return False


_ALUMNI_DEBUG_DUMPED = False


def dump_alumni_overlay(driver: WebDriver, overlay) -> None:
    """One-time dump of the alumni overlay HTML for offline markup inspection."""
    global _ALUMNI_DEBUG_DUMPED
    if _ALUMNI_DEBUG_DUMPED:
        return
    try:
        html = overlay.get_attribute("outerHTML") if overlay is not None else driver.page_source
    except Exception:
        try:
            html = driver.page_source
        except Exception:
            return
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        out_dir = os.path.join(root, "logs")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "hr_alumni_overlay.html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html or "")
        print_lg(f"[hrAiBot] Saved alumni overlay HTML for inspection: {path}")
        _ALUMNI_DEBUG_DUMPED = True
    except Exception:
        pass


def extract_alumni(
    driver: WebDriver,
    job_id: str = "",
    hr_link: str = "",
    click_gap: float = 0.28,
) -> tuple[list[tuple[str, str]], bool]:
    """
    Alumni from "People you can reach out to" → Show all → "In your network" modal.
    Collects each person's name and linkedin.com/in/… profile URL. HR is excluded via hr_link.
    """
    if not job_id:
        job_id = current_job_id(driver)
    slot = people_slot(driver, job_id)
    if slot is None:
        return [], False
    slot_text = (slot.text or "").lower()
    if "people you can reach out to" not in slot_text:
        return [], False

    gap = max(0.12, float(click_gap))
    hr_clean = normalize_profile_url(hr_link) if hr_link and hr_link != "Unknown" else ""
    exclude = {hr_clean} if hr_clean else set()

    try:
        scroll_to_view(driver, slot)
        buffer(gap)
    except Exception:
        pass

    if not open_alumni_modal(slot, driver, gap):
        print_lg("[hrAiBot] Could not open alumni 'Show all' modal (In your network).")
        dump_alumni_overlay(driver, None)
        return [], True

    try:
        alumni = collect_alumni_from_modal(driver, exclude)
    finally:
        close_overlay(driver, gap)

    if not alumni:
        try:
            dbg = driver.execute_script(
                _DEEP_HELPERS_JS
                + "return {open:__modalStrictOpen(), inLinks:__deepAll('a[href*=\"/in/\"]').length,"
                + "modalInLinks:__deepAll('a[href*=\"/in/\"]').filter(function(a){return __inAlumniModal(a);}).length};"
            )
            print_lg(f"[hrAiBot] Alumni collect debug: {dbg}")
        except Exception:
            pass
        dump_alumni_overlay(driver, None)
        print_lg("[hrAiBot] Alumni modal opened but no profile links were collected.")
    else:
        print_lg(f"[hrAiBot] Collected {len(alumni)} alumni profile(s) from modal.")
    return alumni, True


def extract_people(driver: WebDriver, job_id: str = "") -> tuple[list[tuple[str, str]], bool]:
    """
    "People you can reach out to" from the SDUI detail pane.

    Returns (people, had_section). Reads the inline profiles (hiring team + any inline
    alumni). Alumni behind "Show all" open an SDUI overlay and are not collected here.
    """
    if not job_id:
        job_id = current_job_id(driver)
    slot = people_slot(driver, job_id)
    if slot is None:
        return [], False
    try:
        scroll_to_view(driver, slot)
        buffer(0.2)
    except Exception:
        pass
    return profile_pairs_in(slot), True
