"""Screening questions: good/bad words and skip rules (local project)."""

###################################################### APPLICATION INPUTS ######################################################


# >>>>>>>>>>> Easy Apply Questions & Inputs <<<<<<<<<<<

# Give an relative path of your default resume to be uploaded. If file in not found, will continue using your previously uploaded resume in LinkedIn.
default_resume_path = "all resumes/default/resume.pdf"  # (In Development)

# What do you want to answer for questions that ask about years of experience you have, this is different from current_experience?
years_of_experience = "2"  # A number in quotes Eg: "0","1","2","3","4", etc.

# Do you need visa sponsorship now or in future?
require_visa = "No"  # "Yes" or "No"

# What is the link to your portfolio website, leave it empty as "", if you want to leave this question unanswered
website = "https://hetshah17.github.io/portfolio-project/"  # "www.example.bio" or "" and so on....

# Please provide the link to your LinkedIn profile.
linkedIn = "www.linkedin.com/in/het-shah17"  # "https://www.linkedin.com/in/example" or "" and so on...

# What is the status of your citizenship? # If left empty as "", tool will not answer the question. However, note that some companies make it compulsory to be answered
# Valid options are: "U.S. Citizen/Permanent Resident", "Non-citizen allowed to work for any employer", "Non-citizen allowed to work for current employer", "Non-citizen seeking work authorization", "Canadian Citizen/Permanent Resident" or "Other"
us_citizenship = "Other"


## SOME ANNOYING QUESTIONS BY COMPANIES 🫠 ##

# What to enter in your desired salary question (American and European), What is your expected CTC (South Asian and others)?, only enter in numbers as some companies only allow numbers,
desired_salary = 1500000  # 80000, 90000, 100000 or 120000 and so on... Do NOT use quotes
"""
Note: If question has the word "lakhs" in it (Example: What is your expected CTC in lakhs), 
then it will add '.' before last 5 digits and answer. Examples: 
* 2400000 will be answered as "24.00"
* 850000 will be answered as "8.50"
And if asked in months, then it will divide by 12 and answer. Examples:
* 2400000 will be answered as "200000"
* 850000 will be answered as "70833"
"""

# What is your current CTC? Some companies make it compulsory to be answered in numbers...
current_ctc = 900000  # 800000, 900000, 1000000 or 1200000 and so on... Do NOT use quotes
"""
Note: If question has the word "lakhs" in it (Example: What is your current CTC in lakhs), 
then it will add '.' before last 5 digits and answer. Examples: 
* 2400000 will be answered as "24.00"
* 850000 will be answered as "8.50"
# And if asked in months, then it will divide by 12 and answer. Examples:
# * 2400000 will be answered as "200000"
# * 850000 will be answered as "70833"
"""

# (In Development) # Currency of salaries you mentioned. Companies that allow string inputs will add this tag to the end of numbers. Eg:
# currency = "INR"                 # "USD", "INR", "EUR", etc.

# What is your notice period in days?
notice_period = 30  # Any number >= 0 without quotes. Eg: 0, 7, 15, 30, 45, etc.
"""
Note: If question has 'month' or 'week' in it (Example: What is your notice period in months), 
then it will divide by 30 or 7 and answer respectively. Examples:
* For notice_period = 66:
  - "66" OR "2" if asked in months OR "9" if asked in weeks
* For notice_period = 15:"
  - "15" OR "0" if asked in months OR "2" if asked in weeks
* For notice_period = 0:
  - "0" OR "0" if asked in months OR "0" if asked in weeks
"""

# Your LinkedIn headline in quotes Eg: "Software Engineer @ Google, Masters in Computer Science", "Recent Grad Student @ MIT, Computer Science"
linkedin_headline = "Full Stack Developer @ Nife Card | Python, React, FastAPI & GraphQL | Fintech & PayU"  # "Headline" or "" to leave this question unanswered

# Your summary in quotes, use \n to add line breaks if using single quotes "Summary".You can skip \n if using triple quotes """Summary"""
linkedin_summary = """
Full Stack Developer with ~2 years of professional experience, backend-heavy in fintech, plus strong end-to-end project work across the stack. Core strengths: Python, REST/GraphQL APIs, PostgreSQL, multitenancy, and production-grade services; equally comfortable shipping React, Vite, and Tailwind UIs, dashboards, and API-driven frontends from personal and team projects.

At Nife Card I build PayU-integrated prepaid/RuPay systems, including India's first Health & Wellness RuPay Prepaid Card—wrapper APIs, wallet/card flows, loyalty, ODM, feedback, ABHA (NDHM) integration with FastAPI, and microservices for products, taxes, and pricing.

BE in CSE (AI/ML), Gujarat Technical University. IBM and Microsoft certified.
"""

"""
Note: If left empty as "", the tool will not answer the question. However, note that some companies make it compulsory to be answered. Use \n to add line breaks.
"""

# Your cover letter in quotes, use \n to add line breaks if using single quotes "Cover Letter".You can skip \n if using triple quotes """Cover Letter""" (This question makes sense though)
cover_letter = """
Dear Hiring Manager,

I am a full stack developer based in Bangalore. Professionally I have spent about two years in fintech with a backend focus at Nife Card—designing and shipping APIs and services for prepaid card programs, PayU integrations, loyalty, dispute management, and health-wallet flows, including secure ABHA (NDHM) integration with FastAPI, JWT/RSA patterns, and multitenant PostgreSQL.

Alongside that role I have built many full stack projects end to end: React, Vite, and Tailwind on the frontend with REST/GraphQL backends, dashboards, and data visualization. I am deepest in Python, FastAPI, GraphQL, SQLAlchemy, and PostgreSQL, with solid JavaScript/Node experience and the same rigor on logging, authentication, API keys, and email notifications in production.

I hold a BE in CSE (AI/ML) from Gujarat Technical University and certifications from IBM (data science / ML track) and Microsoft (Azure Fundamentals). I would welcome the chance to discuss how I can contribute to your team.

Sincerely,
Het Shah
"""
##> ------ Dheeraj Deshwal : dheeraj9811 Email:dheeraj20194@iiitd.ac.in/dheerajdeshwal9811@gmail.com - Feature ------

# Your user_information_all letter in quotes, use \n to add line breaks if using single quotes "user_information_all".You can skip \n if using triple quotes """user_information_all""" (This question makes sense though)
# We use this to pass to AI to generate answer from information , Assuing Information contians eg: resume  all the information like name, experience, skills, Country, any illness etc.
user_information_all = """
Personal: Het Shah. Date of birth: 17 May 2002. Location: Bangalore, Karnataka, India. Address: 213, 68th Cross, 5th Block, Bhasyam Circle, landmark Venkat School, Rajaji Nagar, Bangalore 560010.
Contact: email 3690.hetshah2002official@gmail.com, phone +91 9913114577. GitHub listed on resume header (add full URL in application fields if asked).

Education: BE in CSE (AI/ML), Gujarat Technical University, CGPA 7.6, 2020–May 2024. Also references strong academic performance at New LJIET context on resume.

Work experience (~2 years FTE): Nife Card — role titled Python Backend Developer / Software Developer on resume; describes self as Full Stack Developer for applications—day-to-day work is backend-heavy with regular React/Vite/Tailwind dashboards and internal tools. Fintech prepaid debit and healthcare cards; RuPay and PayU. Highlights: Health & Wellness RuPay Prepaid Card launch support; PayU modules (issuance, ODR, onboarding, limit management); loyalty module; wrapper APIs for card, wallet, transactions, service requests; ABHA integration service (FastAPI, OTP enrollment, RSA, multitenancy); ODM across PayU/Nife; feedback module; automated email notifications; multitenancy and file logging; Product microservice (products, taxes, pricing rules, pricebooks, party products); GraphQL APIs; notification system with FCM and templates; insurance recommendation logic.

Technical skills: Python, JavaScript; FastAPI, GraphQL, Node.js, Express, SQLAlchemy, Flask; PostgreSQL, MongoDB/Mongoose; React, Vite, Tailwind; AWS S3; Postman, Jira, Bitbucket; authentication, API keys, logging, microservices.

Certifications: Microsoft Azure Fundamentals AZ-900; multiple IBM Coursera courses (data science, SQL, ML, Python, capstone, etc.); Google/Coursera Foundations: Data, Data, Everywhere; some IBM courses marked pursuing on resume.

Languages: English, Hindi, Gujarati.

No medical or disability information provided for applications unless separately required by law.
"""
##<
"""
Note: If left empty as "", the tool will not answer the question. However, note that some companies make it compulsory to be answered. Use \n to add line breaks.
"""

# Name of your most recent employer
recent_employer = "NifeCard Healthcare private limited"  # "", "Lala Company", "Google", "Snowflake", "Databricks"

# Example question: "On a scale of 1-10 how much experience do you have building web or mobile applications? 1 being very little or only in school, 10 being that you have built and launched applications to real users"
confidence_level = "9"  # Any number between "1" to "10" including 1 and 10, put it in quotes ""
##


# >>>>>>>>>>> RELATED SETTINGS <<<<<<<<<<<

## Allow Manual Inputs
# Should the tool pause before every submit application during easy apply to let you check the information?
pause_before_submit = False  # True or False, Note: True or False are case-sensitive
"""
Note: Will be treated as False if `run_in_background = True`
"""

# Should the tool pause if it needs help in answering questions during easy apply?
# Note: If set as False will answer randomly...
pause_at_failed_question = True  # True or False, Note: True or False are case-sensitive
"""
Note: Will be treated as False if `run_in_background = True`
"""
##

# Do you want to overwrite previous answers?
overwrite_previous_answers = False  # True or False, Note: True or False are case-sensitive

################ New Questions Added ################
# When the bot hits a question it doesn't know how to answer (not covered by any of the
# settings above) and `pause_at_failed_question = True`, it asks Groq (GROQ_API_KEY in
# `.env`) using this file first, then resume only if needed, and saves the answer here as
# `custom_question_answers[<question text>] = <answer>` so the same question is answered
# on its own next time — no manual pause. You can still pre-fill entries in this format.
custom_question_answers = {
}
custom_question_answers['Are you okay to work at Banaglore location (Hybrid) ?'] = 'Yes'
custom_question_answers['If “Yes” to the previous question, have you subsequently either obtained citizenship, legal permanent resident status or asylum, from a country other than the ones in the previous question?'] = 'No'
custom_question_answers['What is your major?'] = 'BE in CSE (AI/ML)'
custom_question_answers['What is your highest level of education?'] = 'Bachelor of Science'
custom_question_answers['What is your current cumulative GPA?'] = '3.0 and above'
custom_question_answers['If yes, please provide a list/details of the potential conflict of interest:'] = 'None'
custom_question_answers['What is your expected graduation year?'] = '2024'
custom_question_answers['If yes, who is your current employer?'] = 'NifeCard Healthcare private limited'
custom_question_answers['How many days can you work from the office each week?'] = '4 - 5 Days'
custom_question_answers["If not, it's mandatory to meet one of the interviewers in person. Are you willing to travel for the interview?"] = 'Yes'
custom_question_answers['How many years of experience do you have ?'] = '2'
custom_question_answers['Current company'] = 'NifeCard Healthcare private limited'
custom_question_answers['Are you comfortable working from the Bengaluru office location?'] = 'Yes'
custom_question_answers['What is your notice period (in days)? (mention 0 if immediately available)'] = '30 days'
custom_question_answers['Are you available for the Walk-in interview on 8 August in Bangalore location?'] = 'Yes'
custom_question_answers['Are you willing to relocate to Bangalore location?'] = 'Yes'
custom_question_answers['Current Location Bangalore / Hyderabad '] = 'Bangalore'
custom_question_answers['What is your CGPA out of 10?'] = '7.6'
custom_question_answers['In how many days you can join?'] = '30'
custom_question_answers["What is your Bachelor's GPA on a /10 scale?"] = '7.6'
custom_question_answers['We will have F2F in Bangalore location , will you be available to join us?'] = 'Yes'
custom_question_answers["What is your Official NP? ( Please mention exact NP which is mentioned on OL, if you're currently serving then mention your days left to complete the serving NP)"] = '30'
custom_question_answers['Major / Field of study'] = 'BE in CSE (AI/ML)'
custom_question_answers['Degree'] = 'BE in CSE (AI/ML)'
custom_question_answers['Please select your total years of professional experience:'] = '2 years'
custom_question_answers['Do you have experience in the area of AI Agents / Bots / Gen AI?'] = 'No'
custom_question_answers['Are you based out of Bangalore?'] = 'Yes'
custom_question_answers['What is your Notice Period? (preferably - immediate joiners)'] = '30 days'
custom_question_answers['What is your expected CTC?'] = '1500000'
custom_question_answers['What is your current CTC (Fixed)?'] = '900000'
custom_question_answers['How would you rate your communication and stakeholder engagement skills? (Scale of 1–5)'] = '5'
custom_question_answers['Why Do You Want to Join Our Company?'] = '.'
custom_question_answers['What is your primary reason for seeking a new opportunity?'] = 'Career growth'
custom_question_answers['Have you completed any relevant certifications or training programs? Please list them.'] = 'Microsoft Azure Fundamentals (AZ-900), Foundations: Data, Data, Everywhere (Google, Coursera), Databases and SQL for Data Science with Python (IBM), What is Data Science (IBM), Machine Learning with Python (IBM), Data Science Methodology (IBM), Python for Data Science, AI & Development (IBM), Tools for Data Science (IBM), Applied Data Science Capstone (IBM), Data Analysis with Python (IBM) — Pursuing'
custom_question_answers['Please list the primary technologies you’ve worked with and mention any advanced or latest versions used (e.g., .NET 6, Angular 15, Python 3.11, etc.).'] = 'Python'
custom_question_answers['Which tools, platforms, or technologies are you proficient in? (e.g., Jira, GitHub, MS Project, AI tools, etc.)'] = 'Python, JavaScript, FastAPI, GraphQL, Node.js, Express, SQLAlchemy, REST APIs, Multitenancy Implementation, PostgreSQL, MongoDB, Mongoose, React, Vite, Tailwind CSS, PyCharm, Jupyter Notebook, Flask, SQL, Postman, VS Code, Bitbucket, Jira, AWS S3, Token-based Authentication, RSA Encryption, JWT, API Key Verification, Automated Email Systems, Logging & Monitoring, Microservices Architecture'
custom_question_answers['Have you worked on both small-scale and large-scale projects/products? Please provide examples.'] = 'Designed and built a scalable backend architecture (NiFeCard) currently handling 300+ daily transactions across web and app platforms, engineered with headroom to support significantly higher load.'
custom_question_answers['Have you managed teams before? If yes, what was the team size and structure?'] = 'yes, Team size of 4 people'
custom_question_answers['What will be your notice period?'] = '30 Days'
custom_question_answers['Where are you currently based?'] = 'Bangalore'
custom_question_answers['Please specify your highest completed degree (e.g., B.Tech, M.Tech, MBA, MCA, etc.).'] = 'B.Tech'
custom_question_answers['Please select your total additional months of experience:'] = '3 months'
custom_question_answers['What are the reasons for your job change?'] = "I'm looking for career growth, a place where I can use my skills to build new projects from scratch and take on more ownership. It's a strategic move for me at this stage in my career."
custom_question_answers['what are the major tech stacks you have majorly worked upon?'] = 'Python (FastAPI), REST and GraphQL APIs, PostgreSQL, multi-tenant architecture, MERN stack, JWT/RSA/API key authentication, and payment integrations (PayU, Razorpay)'
custom_question_answers['Can you please provide the details of your current CTC, including the fixed, variable, and RSU/ESOP components?'] = '6(Fixed)+3(Esops)+ Other benifits'
custom_question_answers['Voluntary Self-Identification of Gender *'] = 'Male'
custom_question_answers['Please confirm the Country in which you currently reside?'] = 'Not listed'
custom_question_answers['Other'] = 'https://hetshah17.github.io/portfolio-project/'
custom_question_answers['Experience across software engineering and AI/automation tinkering.'] = 'Full stack developer with 2 years building production systems in fintech and healthtech, now expanding into AI engineering through LLM and RAG projects.'
custom_question_answers['Expected CTC'] = '1500000'
custom_question_answers['Current CTC'] = '900000'
custom_question_answers['Notice Period'] = '30 days'
custom_question_answers['If you were referred, who referred you?'] = 'None'
custom_question_answers['How many years of overall experience do you have?'] = '0-5 years'
custom_question_answers['Do you have 8+ years of experience working with React.js and modern JavaScript (ES6+), including Hooks and state management libraries such as Redux?'] = 'No'
custom_question_answers['What is your notice period?'] = '30'
custom_question_answers['What is your Expected Annual Salary ?'] = '1500000'
custom_question_answers['What is your Current Annual Salary?'] = '900000'
custom_question_answers['Which Angular version(s) have you worked on? (e.g.,16, 17, 18)'] = '22'
custom_question_answers['What is your graduation year?'] = '2024'



