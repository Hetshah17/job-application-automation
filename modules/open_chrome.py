"""Chrome / WebDriver session setup — local project."""

import os
import re
import shutil
import subprocess
import sys

from modules.helpers import get_default_temp_profile, make_directories
from config.settings import run_in_background, stealth_mode, disable_extensions, safe_mode, file_name, failed_file_name, logs_folder_path, generated_resume_path, uc_chrome_major_version
from config.questions import default_resume_path
if stealth_mode:
    import undetected_chromedriver as uc
else: 
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    # from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from modules.helpers import find_default_profile_directory, critical_error_log, print_lg
from selenium.common.exceptions import SessionNotCreatedException


def _windows_chrome_major_from_registry() -> int | None:
    try:
        import winreg
        for hive, subkey in (
            (winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Google\Chrome\BLBeacon"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Google\Chrome\BLBeacon"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    ver, _ = winreg.QueryValueEx(k, "version")
                m = re.match(r"(\d+)", str(ver).strip())
                if m:
                    return int(m.group(1))
            except OSError:
                continue
    except Exception:
        pass
    return None


def _detect_installed_chrome_major() -> int | None:
    '''
    Read major Chrome/Chromium version from the installed browser (avoids uc downloading wrong ChromeDriver).
    '''
    if sys.platform.startswith("win"):
        reg_ver = _windows_chrome_major_from_registry()
        if reg_ver is not None:
            return reg_ver

    exes: list[str] = []
    if sys.platform.startswith("win"):
        for base in (
            os.environ.get("PROGRAMFILES"),
            os.environ.get("PROGRAMFILES(X86)"),
            r"C:\Program Files",
            r"C:\Program Files (x86)",
        ):
            if not base:
                continue
            p = os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
            if os.path.isfile(p):
                exes.append(p)
        seen: set[str] = set()
        exes = [x for x in exes if not (x in seen or seen.add(x))]
    elif sys.platform == "darwin":
        p = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if os.path.isfile(p):
            exes.append(p)
    else:
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            w = shutil.which(name)
            if w:
                exes.append(w)
                break

    kw_variants: list[dict] = [{}]
    if sys.platform.startswith("win") and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kw_variants.append({"creationflags": subprocess.CREATE_NO_WINDOW})

    for exe in exes:
        for run_kw in kw_variants:
            try:
                cp = subprocess.run(
                    [exe, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=25,
                    **run_kw,
                )
                text = (cp.stdout or "") + (cp.stderr or "")
                m = re.search(r"(?:Chrome|Chromium)\s+(\d+)\.", text, re.I)
                if m:
                    return int(m.group(1))
            except Exception:
                continue
    return None


def createChromeSession(isRetry: bool = False):
    make_directories([file_name,failed_file_name,logs_folder_path+"/screenshots",default_resume_path,generated_resume_path+"/temp"])
    # Set up WebDriver with Chrome Profile
    options = uc.ChromeOptions() if stealth_mode else Options()
    if run_in_background:   options.add_argument("--headless")
    if disable_extensions:  options.add_argument("--disable-extensions")

    print_lg("IF YOU HAVE MORE THAN 10 TABS OPENED, PLEASE CLOSE OR BOOKMARK THEM! Or it's highly likely that application will just open browser and not do anything!")
    profile_dir = find_default_profile_directory()
    if isRetry:
        print_lg("Will login with a guest profile, browsing history will not be saved in the browser!")
    elif profile_dir and not safe_mode:
        options.add_argument(f"--user-data-dir={profile_dir}")
    else:
        print_lg("Logging in with a guest profile, Web history will not be saved!")
        guest_dir = get_default_temp_profile()
        try:
            os.makedirs(guest_dir, exist_ok=True)
        except OSError as e:
            print_lg(f"Warning: could not create guest profile dir {guest_dir}: {e}")
        options.add_argument(f"--user-data-dir={guest_dir}")
    if stealth_mode:
        # try: 
        #     driver = uc.Chrome(driver_executable_path="C:\\Program Files\\Google\\Chrome\\chromedriver-win64\\chromedriver.exe", options=options)
        # except (FileNotFoundError, PermissionError) as e: 
        #     print_lg("(Undetected Mode) Got '{}' when using pre-installed ChromeDriver.".format(type(e).__name__)) 
            print_lg("Downloading Chrome Driver... This may take some time. Undetected mode requires download every run!")
            uc_kw: dict = {"options": options}
            v_main = uc_chrome_major_version
            if v_main is None:
                v_main = _detect_installed_chrome_major()
                if v_main is not None:
                    print_lg(f"Auto-detected Chrome major version for driver match: {v_main}")
            if v_main is not None:
                uc_kw["version_main"] = v_main
            elif uc_chrome_major_version is None:
                print_lg("Could not detect Chrome version; undetected_chromedriver will guess (set uc_chrome_major_version in settings.py if driver mismatches).")
            if sys.platform.startswith("win"):
                uc_kw["use_subprocess"] = True
            driver = uc.Chrome(**uc_kw)
    else: driver = webdriver.Chrome(options=options) #, service=Service(executable_path="C:\\Program Files\\Google\\Chrome\\chromedriver-win64\\chromedriver.exe"))
    driver.maximize_window()
    wait = WebDriverWait(driver, 5)
    actions = ActionChains(driver)
    return options, driver, actions, wait

try:
    options, driver, actions, wait = None, None, None, None
    options, driver, actions, wait = createChromeSession()
except SessionNotCreatedException as e:
    critical_error_log("Failed to create Chrome Session, retrying with guest profile", e)
    options, driver, actions, wait = createChromeSession(True)
except Exception as e:
    msg = (
        "Chrome or the driver failed to start. Update Chrome, check your network, "
        "and try setting safe_mode = True in config/settings.py if problems continue."
    )
    if isinstance(e,TimeoutError): msg = "Couldn't download Chrome-driver. Set stealth_mode = False in config!"
    print_lg(msg)
    critical_error_log("In Opening Chrome", e)
    from pyautogui import alert
    alert(msg, "Error in opening chrome")
    try: driver.quit()
    except NameError: exit()
    
