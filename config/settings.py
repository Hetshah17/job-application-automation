"""Bot behavior and timing — LinkedIn apply automation (local project)."""


###################################################### CONFIGURE YOUR BOT HERE ######################################################

# >>>>>>>>>>> LinkedIn Settings <<<<<<<<<<<

# Keep the External Application tabs open?
close_tabs = False                  # True or False, Note: True or False are case-sensitive
'''
Note: RECOMMENDED TO LEAVE IT AS `True`, if you set it `False`, be sure to CLOSE ALL TABS BEFORE CLOSING THE BROWSER!!!
'''

# Follow easy applied companies
follow_companies = False            # True or False, Note: True or False are case-sensitive

## Upcoming features (In Development)
# # Send connection requests to HR's 
# connect_hr = True                  # True or False, Note: True or False are case-sensitive

# # What message do you want to send during connection request? (Max. 200 Characters)
# connect_request_message = ""       # Leave Empty to send connection request without personalized invitation (recommended to leave it empty, since you only get 10 per month without LinkedIn Premium*)

# Do you want the program to run continuously until you stop it? (Beta)
run_non_stop = False                # True or False, Note: True or False are case-sensitive
'''
Note: Will be treated as False if `run_in_background = True`
'''
alternate_sortby = True             # True or False, Note: True or False are case-sensitive
cycle_date_posted = True            # True or False, Note: True or False are case-sensitive
stop_date_cycle_at_24hr = True      # True or False, Note: True or False are case-sensitive





# >>>>>>>>>>> RESUME GENERATOR (Experimental & In Development) <<<<<<<<<<<

# Give the path to the folder where all the generated resumes are to be stored
generated_resume_path = "all resumes/" # (In Development)





# >>>>>>>>>>> Global Settings <<<<<<<<<<<

# CSV history paths (relative to project root). Folder `all excels` is created on bot start (open_chrome.make_directories); create it manually if you run app.py or other tools before the bot.
# Sentence after the last "/" is the file name.
file_name = "all excels/all_applied_applications_history.csv"
failed_file_name = "all excels/all_failed_applications_history.csv"
logs_folder_path = "logs/"

# Set the maximum amount of time allowed to wait between each click in secs
click_gap = 2.0                     # Max pause (seconds) between steps/clicks. Non-negative number (int/float). Increase to slow down.

# Extra pause after finishing each application (submit/external open), helps reduce “too fast” application cadence.
application_gap = 8.0               # Non-negative number (seconds). Recommended 6–20 for safer pacing.

# runAiBot.py Easy Apply only: enforce a random total duration (from first click through submit) so each application is not instant. Set both to 0 to disable.
easy_apply_min_duration_sec = 15.0  # seconds; 0 disables pacing
easy_apply_max_duration_sec = 20.0  # seconds; must be >= min when both > 0

# hrAiBot.py only: seconds between steps while scraping each job (outreach modal, scrolls, pagination). Lower = faster; if LinkedIn skips UI, raise toward 0.7–1.0. Does not change runAiBot apply flow.
hr_ai_bot_click_gap = 0.28          # float, 0.0–3.0 recommended (slightly faster default; raise if UI flakes)

# True = headless Chrome (lower visibility). Also forces pause_at_failed_question, pause_before_submit, and run_non_stop to False in runAiBot.py.
run_in_background = False           # True or False, case-sensitive

# If you want to disable extensions then set disable_extensions as True (Better for performance)
disable_extensions = False          # True or False, Note: True or False are case-sensitive

# Run in safe mode. Set this true if chrome is taking too long to open or if you have multiple profiles in browser. This will open chrome in guest profile!
safe_mode = True                    # True or False, Note: True or False are case-sensitive

# Do you want scrolling to be smooth or instantaneous? (Can reduce performance if True)
smooth_scroll = False               # True or False, Note: True or False are case-sensitive

# If enabled (True), the program would keep your screen active and prevent PC from sleeping. Instead you could disable this feature (set it to false) and adjust your PC sleep settings to Never Sleep or a preferred time. 
keep_screen_awake = True            # True or False, Note: True or False are case-sensitive (Note: Will temporarily deactivate when any application dialog boxes are present (Eg: Pause before submit, Help needed for a question..))

# Run in undetected mode (undetected-chromedriver). Can help with LinkedIn; less stable than stock Selenium. Recommended False if you hit driver/session issues.
stealth_mode = True                # True or False, case-sensitive

# If stealth_mode True: Chrome *major* version for undetected-chromedriver (e.g. 146). None = auto-detect from installed Chrome when possible; set manually if detection fails.
uc_chrome_major_version = None     # None = registry + chrome.exe detection; set e.g. 146 if driver still mismatches

# Do you want to get alerts on errors related to AI API connection?
showAiErrorAlerts = False            # True or False, Note: True or False are case-sensitive

# Use ChatGPT for resume building (Experimental Feature can break the application. Recommended to leave it as False) 
# use_resume_generator = False       # True or False, Note: True or False are case-sensitive ,   This feature may only work with 'stealth_mode = True'. As ChatGPT website is hosted by CloudFlare which is protected by Anti-bot protections!







