from pathlib import Path
import ollama
import pydantic
from typing import Literal
from pydantic import BaseModel, ValidationError
import pandas as pd
import re
import json

print("\033[H\033[2J\033[3J", end="")  # clear terminal on run
# print(f" pydantic: {pydantic.__version__}")
# ---- SETTINGS: change these to test another prompt ----
MODEL = "llama3.2"
USE_CACHE = True  # False = ask the model again, even if the answer is saved
JOB_VERSION = "v5"  # step 2-4, reading the ads (v5 is best)
PROFILE_VERSION = "v4"  # step 5, reading the CVs (v4 is best)
MATCH_VERSION = "v3"  # step 6-7, matching (v3 is best)
LETTER_VERSION = "v7"  # step 8, cover letters (v7 is best)
CHECK_VERSION = "v2"  # step 9, the fact checker (v2 is best)
# -------------------------------------------------------
DATA = Path(__file__).parent / "data"


class JobAd(BaseModel):
    """The fields we want from every job ad. The model must answer in this shape."""

    title: str
    company: str
    level: Literal["junior", "mid", "senior", "unknown"]
    remote: Literal["remote", "hybrid", "on-site", "unknown"]
    must_have: list[str]
    nice_to_have: list[str]
    salary: str | None
    deadline: str | None


# 2
# Prompt v1 (keep every version for the prompt log in step 3)
SYSTEM_JOB_V1 = "You read a job ad and fill in the fields of the schema. Use only facts from the ad."
# PROMPT LOG (step 3), score = level / remote / must-have skills found
# v1 (2026-12-29): base prompt above
#    -> level 8/10  remote 10/10  skills 27/33
#    misses: 03 0/4 (model wrote long phrases, "knowledge of Java or Go"),
#            05 level unknown vs junior, 07 level mid vs junior

SYSTEM_JOB_V2 = "You read a job ad and fill in the fields of the schema. Use only facts from the ad. List must_have as short skill names only, e.g. 'Rust or C++', not 'knowledge of Rust or C++'."
# v2: + "List must_have as short skill names only" (example not from any ad)
#    -> level 8/10  remote 10/10  skills 33/33
#    skills fixed (03 0/4 -> 4/4). still wrong: 05 level unknown vs junior, 07 level mid vs junior

# v3: v2 + one few-shot example (made-up ad, in none of the 10 ads)
EXAMPLE_AD = "Junior Data Engineer - Nordfish AB. 1-2 years with Rust or C++ and Airflow. Remote. Apply by 3 March."
EXAMPLE_ANSWER = '{"title": "Junior Data Engineer", "company": "Nordfish AB", "level": "junior", "remote": "remote", "must_have": ["Rust or C++", "Airflow"], "nice_to_have": [], "salary": null, "deadline": "3 March"}'
#    -> level 6/10  remote 10/10  skills 30/33   (WORSE than v2)
#    the example pulled answers toward it: 02 unknown -> junior, 10 mid -> senior,
#    and shorter skill lists (missed Excel, customer service, inglés)
# BEST = v2: the one short-skill-names rule fixed skills without changing level.

# V3 = same instructions as V2, plus the Nordfish example (EXAMPLE_AD / EXAMPLE_ANSWER)
SYSTEM_JOB_V3 = SYSTEM_JOB_V2

SYSTEM_JOB_V4 = (
    SYSTEM_JOB_V2
    + " use null when the ad gives no salary or deadline, and never guess."
)

SYSTEM_JOB_V5 = (
    SYSTEM_JOB_V2
    + " Copy salary and deadline exactly as the ad writes them."
    + " use null when the ad gives no salary or deadline, and never guess."
)

SYSTEM_JOB_V6 = (
    SYSTEM_JOB_V2
    + " Copy salary and deadline exactly as the ad writes them."
    + " use null when the ad gives no salary or deadline, and never guess."
    + " If the ad says 'X or Y', keep it as ONE item, e.g. 'Rust or C++', never as two items."
)

# PROMPT LOG (step 4), invented values = salary + deadline + skills not in the ad (before the code check)
# v1 -> invented 3 (03: three long phrases)        level 8/10  remote 10/10  skills 27/33
# v2 -> invented 0                                 level 8/10  remote 10/10  skills 33/33
# v3 -> invented 1 (08 "English")                  level 6/10  remote 10/10  skills 30/33
# v4 -> invented 1 (03 "leadership/mentoring")     level 8/10  remote 10/10  skills 33/33, lost the real salary in 06
# v5 -> invented 0                                 level 8/10  remote 10/10  skills 33/33
# v6 -> invented 1 (09 "problem-solving skills")   level 8/10  remote 10/10  skills 32/33, "X or Y" still split
# BEST = v5. "X or Y" is fixed in code instead (join_or).

SYSTEM_JOBS = {
    "v1": SYSTEM_JOB_V1,
    "v2": SYSTEM_JOB_V2,
    "v3": SYSTEM_JOB_V3,
    "v4": SYSTEM_JOB_V4,
    "v5": SYSTEM_JOB_V5,
    "v6": SYSTEM_JOB_V6,
}  # list of available jobs
SYSTEM_JOB = SYSTEM_JOBS[JOB_VERSION]  # look up the prompt text for the chosen version


def extract_job(text):
    """Send one job ad to the model and return it as a JobAd (None if it fails twice)"""
    # build the conversation: instructions first, the ad last
    messages = [{"role": "system", "content": SYSTEM_JOB}]
    if JOB_VERSION == "v3":  # few-shot: show one example first
        messages.append(
            {"role": "user", "content": f"### JOB AD ###\n{EXAMPLE_AD}\n### END ###"}
        )
        messages.append({"role": "assistant", "content": EXAMPLE_ANSWER})
    messages.append({"role": "user", "content": f"### JOB AD ###\n{text}\n### END ###"})

    # try twice: if the answer does not fit JobAd, ask once more
    for attempt in range(2):
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            format=JobAd.model_json_schema(),  # force the JobAd shape
            options={"temperature": 0},  # same answer every run
        )
        try:
            return JobAd.model_validate_json(response.message.content or "")
        except ValidationError as e:
            print(f" try{attempt} failed")
            print(e.errors())
    return None


def join_or(skills, ad_text):
    """Put 'Java', 'Go' back together when the ad says 'Java or Go'"""
    joined = []
    for skill in skills:
        # does the ad say "<previous skill> or <this skill>"? then make them one item
        if joined and f"{joined[-1]} or {skill}".lower() in ad_text:
            joined[-1] = f"{joined[-1]} or {skill}"
        else:
            joined.append(skill)
    return joined


# loop over ads
ads = DATA / "job_ads"
jobs = {}

# save
CACHE = Path(__file__).parent / "CACHE"
CACHE.mkdir(exist_ok=True)  # make the folder if it doesn't exist yet


print("JOB APPLICATION ASSISTANT")
print("Reads 10 job ads and 2 CVs, and matches them.")
print(f"MODEL = {MODEL} did this. CODE = our Python did this.")

print("\n---- 1-2. Read the job ads ----")
print(
    f"MODEL: turns each ad into fixed fields (title, level, skills...). Prompt {JOB_VERSION}."
)
print(
    "CODE:  checks that the fields are valid, and keeps only skills that are in the ad."
)
print("✓ = the ad was read, ✗ = the model failed twice.\n")
print(f"{'ad':4}{'title':42}company")
print("-" * 90)
# go through every ad file, 01 to 10, and store each JobAd in jobs
for ad in sorted(ads.glob("*.txt")):
    print(
        f"{ad.name[:2]:4}", end="", flush=True
    )  # flush: show the number while we wait
    # use the saved answer if we have one, else ask the model and save it
    saved = CACHE / f"{ad.stem}_{JOB_VERSION}.json"
    if USE_CACHE and saved.exists():
        job = JobAd.model_validate_json(saved.read_text())
    else:
        job = extract_job(ad.read_text())
        if job is not None:
            saved.write_text(job.model_dump_json(indent=2))
    if job is not None:
        ad_text = ad.read_text().lower()
        job.must_have = join_or(job.must_have, ad_text)
        # code check: keep only the skills that are really in the ad text
        job.must_have = [skill for skill in job.must_have if skill.lower() in ad_text]
    jobs[ad.name] = job  # key = filename, same as the "file" column in labels
    if job is None:
        print("✗ extraction failed")
    else:
        print(f"✓ {job.title:40}{job.company}")


# compare

# TEST SET: job_labels.csv holds the right answers. It is only used for scoring,
# the model never sees it, and no prompt example comes from the ads.
# Limit: the best prompt was picked on the same 10 ads we score on, so the score
# is probably a bit optimistic for new ads.
labels = pd.read_csv(DATA / "job_labels.csv", keep_default_na=False)
# print(labels)

level_points = 0
remote_points = 0
skills_found = 0
skills_total = 0

results = []  # one dict per ad, printed as a table below


def mark(model, label):
    """✓ when the model matches my label, else ✗ with the right answer"""
    if model == label:
        return f"✓ {model}"
    return f"✗ {model} (label {label})"


# compare: one row = my labels for one ad, job = the model's answer for the same ad
for row in labels.itertuples():
    job = jobs.get(row.file)
    if job is None:  # extraction failed, go to the next ad
        results.append({"ad": str(row.file)[:2], "level": "extraction failed"})
        continue
    if job.level == row.level:
        level_points += 1
    if job.remote == row.remote:
        remote_points += 1
    # wanted = my skills, skills = the model's skills (lowercase)
    wanted = str(row.must_have).split(";") if row.must_have else []
    skills = [item.lower() for item in job.must_have]

    found = 0
    missing = []
    # look for each of my skills in the model's list
    for item in wanted:
        # "Java or Go" also counts if the model only wrote "Java" or "Go"
        options = [item.lower()] + item.lower().split(" or ")
        if any(option in skills for option in options):
            found += 1
        else:
            missing.append(item)

    # add this ad to the totals and save its row for the table
    skills_found += found
    skills_total += len(wanted)
    results.append(
        {
            "ad": str(row.file)[:2],
            "level": mark(job.level, row.level),
            "remote": mark(job.remote, row.remote),
            "skills": f"{found}/{len(wanted)}",
            "missing": ", ".join(missing),
        }
    )

print("\n---- 3. How often is the model right? ----")
print("MODEL: gave the level, remote and skills.")
print("CODE:  compares them with the right answers in job_labels.csv.")
print(
    "✓ = same as the label, ✗ = wrong. skills = must-have skills found / in the label.\n"
)
print(f"{'ad':4}{'level':26}{'remote':22}{'skills':8}missing")
print("-" * 90)
# print one line per ad
for r in results:
    print(
        f"{r['ad']:4}{r.get('level', ''):26}{r.get('remote', ''):22}{r.get('skills', ''):8}{r.get('missing', '')}"
    )
print(
    f"\nTOTAL   level {level_points}/10   remote {remote_points}/10   skills {skills_found}/{skills_total}"
)

# ---- 4. Don't invent ----
print("\n---- 4. Does the model make things up? ----")
print("MODEL: gave the salary, deadline and skills.")
print("CODE:  counts the ones that are not in the ad. Goal: 0.")
print("✓ = nothing made up, ✗ = made up (shows what).\n")
print(f"{'ad':4}{'salary':26}{'deadline':22}skills")
print("-" * 90)

invented_salary = 0
invented_deadline = 0
invented_skill = 0

invented_total = 0


def has_number(value):
    """True if the text has at least one digit, e.g. '31 January'"""
    # value or "": None becomes empty text, because we can't loop over None
    return any(char.isdigit() for char in value or "")


# count values the model made up: my label says "unknown", but the model gave one
for row in labels.itertuples():
    job = jobs.get(row.file)
    if job is None:
        continue
    salary_mark, deadline_mark, made_up = "✓", "✓", []  # one table row per ad
    # salary
    if row.salary == "unknown" and has_number(job.salary):
        invented_salary += 1
        salary_mark = f"✗ {job.salary}"
    # deadline (same check)
    if row.deadline == "unknown" and has_number(job.deadline):
        invented_deadline += 1
        deadline_mark = f"✗ {job.deadline}"

    # skills: invented if the words are not in the ad text
    ad_text = (DATA / "job_ads" / str(row.file)).read_text().lower()
    for skill in job.must_have:
        if skill.lower() not in ad_text:
            invented_skill += 1
            made_up.append(skill)
    skills_mark = f"✗ {', '.join(made_up)}" if made_up else "✓"
    print(f"{str(row.file)[:2]:4}{salary_mark:26}{deadline_mark:22}{skills_mark}")

invented_total = invented_salary + invented_deadline + invented_skill
print(
    f"\nTOTAL   invented salary {invented_salary}   deadline {invented_deadline}   skills {invented_skill}   all {invented_total}"
)

# ---- 5. Turn a CV into a profile ----

CV_JORDAN_LEE = DATA / "cvs" / "jordan_lee.txt"
CV_SAM_RIVERA = DATA / "cvs" / "sam_rivera.txt"

# PROMPT LOG (step 5), checked by hand against both CVs
# v1 -> Sam: two warehouse jobs ended up in education. Jordan ok
# v2 -> Sam ok. Jordan: pandas missing
# v3 -> Sam ok, pandas back. Jordan: "presenting to groups" missing
# v4 -> Sam ok (also keeps "basic Docker"). Jordan: only pandas missing, from "Python (pandas, basics)"
# BEST = v4. Known miss: pandas for Jordan. Step 6 checks the full CV text, so it does not affect the matching.

# v1: base prompt
SYSTEM_PROFILE_V1 = "Read CV and extract according to schemas. List every skill the CV mentions. Use only facts from the CV"

# v2: v1 + keep jobs out of education
SYSTEM_PROFILE_V2 = (
    SYSTEM_PROFILE_V1
    + ". education: only what is under 'Education' in the CV. Jobs go in experience, never in education."
)

# v3: v2 + split skills in brackets
SYSTEM_PROFILE_V3 = (
    SYSTEM_PROFILE_V2
    + " Skills in brackets are their own items, e.g. 'Java (Spring)' becomes 'Java' and 'Spring'."
)

# v4: same instructions as v2 + one example (invented person)
SYSTEM_PROFILE_V4 = SYSTEM_PROFILE_V2
EXAMPLE_CV = """Alex Berg
Skills
Java (Spring, basics), Linux, running workshops.
Experience
2018-2022: Baker, Old Town Bakery.
Education
2023: Web course (3 months)."""
EXAMPLE_PROFILE = '{"name": "Alex Berg", "skills": ["Java", "Spring", "Linux", "running workshops"], "education": ["Web course (3 months)"], "experience": [{"role": "Baker", "place": "Old Town Bakery", "year": "2018-2022"}]}'

SYSTEM_PROFILES = {
    "v1": SYSTEM_PROFILE_V1,
    "v2": SYSTEM_PROFILE_V2,
    "v3": SYSTEM_PROFILE_V3,
    "v4": SYSTEM_PROFILE_V4,
}
SYSTEM_PROFILE = SYSTEM_PROFILES[PROFILE_VERSION]


class Experience(BaseModel):
    """One job in a CV. Used as a list inside Profile."""

    role: str
    place: str
    year: str


class Profile(BaseModel):
    """The fields we want from every cv. The model must answer in this shape."""

    name: str
    skills: list[str]
    education: list[str]
    experience: list[Experience]


def extract_profile(text):
    """Send one cv to the model and return it as a Profile"""
    messages = [{"role": "system", "content": SYSTEM_PROFILE}]
    if PROFILE_VERSION == "v4":  # few-shot: show one example first
        messages.append(
            {
                "role": "user",
                "content": f"### CV ###\n{EXAMPLE_CV}\n### END ###",
            }
        )
        messages.append({"role": "assistant", "content": EXAMPLE_PROFILE})

    messages.append({"role": "user", "content": f"### CV ###\n{text}\n### END ###"})

    for attempt in range(2):
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            format=Profile.model_json_schema(),
            options={"temperature": 0},
        )
        try:
            return Profile.model_validate_json(response.message.content or "")
        except ValidationError as e:
            print(f"try {attempt} failed")
            print(e.errors())

    return None


def profile_saved(cv_path):
    """Same as extract_profile(), but saves the answer so the next run is fast"""
    saved = CACHE / f"profile_{cv_path.stem}_{PROFILE_VERSION}.json"
    if USE_CACHE and saved.exists():
        return Profile.model_validate_json(saved.read_text())
    profile = extract_profile(cv_path.read_text())
    if profile is not None:
        saved.write_text(profile.model_dump_json(indent=2))
    return profile


sam = profile_saved(CV_SAM_RIVERA)
jordan = profile_saved(CV_JORDAN_LEE)


print("\n---- 5. Read the CVs ----")
print(f"MODEL: turns each CV into a profile. Prompt {PROFILE_VERSION}.")
print("CODE:  checks that the profile is valid, and counts the items.\n")
print(f"{'cv':30}{'skills':12}{'education':14}jobs")
print("-" * 90)
for profile in (sam, jordan):
    if profile is None:
        print("✗ extraction failed")
    else:
        print(
            f"✓ {profile.name:28}{len(profile.skills):<12}{len(profile.education):<14}{len(profile.experience)}"
        )

# ---- 6. Skill by skill, with evidence ----


SYSTEM_MATCH_V1 = "Does the CV show this skill? met is true only if it does. evidence is an exact quote from the CV, or an empty string"

# v2: v1 + short quote from one line, without the heading
SYSTEM_MATCH_V2 = (
    SYSTEM_MATCH_V1
    + ". Copy the quote character for character from ONE line of the CV, at most 10 words. Never include headings."
)

# v3: v2 + a related skill is not proof
SYSTEM_MATCH_V3 = (
    SYSTEM_MATCH_V2
    + " The quote must show this exact skill. A related skill is not proof: 'PostgreSQL' does not show 'Oracle'."
    + " If you are not sure, met is false and evidence is an empty string."
)

SYSTEM_MATCHES = {
    "v1": SYSTEM_MATCH_V1,
    "v2": SYSTEM_MATCH_V2,
    "v3": SYSTEM_MATCH_V3,
}
SYSTEM_MATCH = SYSTEM_MATCHES[MATCH_VERSION]


class MatchSkill(BaseModel):
    """The answer for one skill: does the CV show it, and where?"""

    skill: str
    met: bool
    evidence: str


class CheckedSkill(MatchSkill):
    """A MatchSkill after the code check. found_by = who found the proof"""

    found_by: str = "model"


def match_skill(skill, cv_text):
    """Ask the model if the CV shows one skill, e.g. "Python". Returns a MatchSkill"""
    messages = [{"role": "system", "content": SYSTEM_MATCH}]
    messages.append(
        {
            "role": "user",
            "content": f"### SKILL ###\n{skill}\n### CV ###\n{cv_text}\n### END ###",
        }
    )

    for attempt in range(2):
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            format=MatchSkill.model_json_schema(),
            options={"temperature": 0},
        )
        try:
            return MatchSkill.model_validate_json(response.message.content or "")
        except ValidationError as e:
            print(f"try {attempt} failed")
            print(e.errors())

    return None


def names_skill(skill, evidence):
    """True if the quote names the skill. For "Java or Go", one of them is enough"""
    skill = skill.lower().replace("inglés", "english")  # step 10: the Spanish ad
    for option in skill.split(" or "):
        # \b = whole words only, so "R" doesn't match inside "REST"
        if re.search(rf"\b{re.escape(option)}\b", evidence, re.IGNORECASE):
            return True
    return False


def find_in_cv(skill, cv_text):
    """The first CV line that names the skill, or an empty string"""
    for line in cv_text.splitlines():
        if names_skill(skill, line):
            return line.strip()
    return ""


# Why the code also searches: the model missed skills that are in the CV. For Jordan
# and Excel it quoted "pivot tables, formulas", without the word Excel, so the code
# said no. Jordan got 50% on ad 02 with all four skills in the CV.
# Weakness: a line like "no experience with Java" would count as proof for Java.
def check_evidence(result, cv_text):
    """Code check: is the model's quote real proof? If not, search the CV with code"""
    checked = CheckedSkill(**result.model_dump())

    # 1. the model's quote must be in the CV and name the skill
    named = names_skill(result.skill, result.evidence)
    found = result.evidence != "" and result.evidence.lower() in cv_text.lower()
    if result.met and found and named:
        return checked

    # 2. the quote was not good enough: look for the skill in the CV ourselves
    line = find_in_cv(result.skill, cv_text)
    if line:
        checked.met = True
        checked.evidence = line
        checked.found_by = "code"
    else:
        checked.met = False
    return checked


def match(job, cv_text):
    results = []
    for skill in job.must_have:
        result = match_skill(skill, cv_text)
        if result is None:
            result = MatchSkill(skill=skill, met=False, evidence="")
        result.skill = skill
        results.append(check_evidence(result, cv_text))
    return results


def match_saved(file, job, cv_name, cv_text):
    """Same as match(), but saves the answer so the next run is fast.
    Set USE_CACHE = False for one run after changing the checks in step 6."""
    saved = CACHE / f"match_{cv_name}_{file[:2]}_{JOB_VERSION}_{MATCH_VERSION}.json"
    if USE_CACHE and saved.exists():
        return [CheckedSkill(**item) for item in json.loads(saved.read_text())]
    results = match(job, cv_text)
    saved.write_text(json.dumps([result.model_dump() for result in results], indent=2))
    return results


def code_reason(result, cv_text):
    """The reason for the ✓ or ✗ from the code check, in a few words"""
    if result.met and result.found_by == "code":
        return "model missed it, CODE found it"
    if result.met:
        return "model's quote is ok"
    if result.evidence == "":
        return "no quote"
    if result.evidence.lower() not in cv_text.lower():
        return "quote is not in the CV"
    return "quote doesn't name the skill"


print("\n---- 6. Does the CV show the skill? ----")
print(f"MODEL: finds a quote in the CV for each skill. Prompt {MATCH_VERSION}.")
print("CODE:  decides ✓ or ✗. The quote must be in the CV and name the skill.")
print("       If the quote is not good enough, the code searches the CV itself.")
sam_cv = CV_SAM_RIVERA.read_text()

# test on two ads: 01 fits Sam (should be ✓), 03 does not (should be ✗)
for file in ("01_greenleaf_junior_python.txt", "03_cobalt_senior_backend.txt"):
    job = jobs[file]
    print(f"\nSam Rivera / {job.title}, {job.company}")
    print(f"{'skill':34}{'CODE: decision':32}quote")
    print("-" * 90)
    for result in match_saved(file, job, CV_SAM_RIVERA.stem, sam_cv):
        symbol = "✓" if result.met else "✗"
        reason = code_reason(result, sam_cv)
        print(f"{symbol} {result.skill:32}{reason:32}{result.evidence or '-'}")


# ---- 7. The score is calculated by code ----

# RANKING WITHOUT THE PROGRAM (made before looking at the scores, to compare with)
# Sam:    1. ad 01  junior job that fits a junior, has Python, SQL and Git
#         2. ad 08  has Python, SQL, Git and English. The ad doesn't ask for Spanish,
#                   but it is written in Spanish, so some Spanish probably helps
#         3. ad 07  similar experience: built a chatbot with a language model
# Jordan: 1. ad 02  knows SQL, Excel, Power BI and Python
#         2. ad 10  BI job, knows SQL and Power BI
#         3. ad 01  changing careers, so a junior job could fit
#
# COMPARISON WITH THE PROGRAM
# Sam: we agree on 01 and 08. I chose 07 because I read between the lines: the CV shows
# similar techniques, even though the API experience is different. The program only
# looks for the exact skill name, so 07 got 33% and it chose 04 instead.
# Jordan: we agree on 02 and 01. 10 was the wrong choice from me: it asks for 3 years of
# experience with SQL and data modelling, which Jordan does not have. The program chose
# 04, but that ad asks for 2-4 years. It only checks skills, not years of experience.
# After step 10 (inglés = English) ad 08 is second for Jordan with 75%, and 04 is out of
# the top three. For Sam, 04 is still third.
# Changed after the first scores: the code now searches the CV when the model misses a
# skill (Jordan went from 50% to 100% on ad 02). Only tested on these two CVs.


def score(results):
    """calculate total score and show in percent"""
    if not results:
        return 0
    met = sum(result.met for result in results)
    return round(100 * met / len(results))


print("\n---- 7. Which jobs fit best? ----")
print("MODEL: finds the quotes, same as in step 6. It never sees or gives a score.")
print("CODE:  checks the quotes, calculates the score and sorts the ads.")
print("Score = share of must-have skills with ✓. The first run is slow.")

best = {}  # the top ad for each CV, used for the letters in step 8
for cv_name, cv_path in (("Sam Rivera", CV_SAM_RIVERA), ("Jordan Lee", CV_JORDAN_LEE)):
    cv_text = cv_path.read_text()
    ranking = []  # one (score, file, results) per ad
    for file, job in jobs.items():
        if job is None:
            continue
        results = match_saved(file, job, cv_path.stem, cv_text)
        ranking.append((score(results), file, results))
    # highest score first. Ads with the same score stay in ad order
    ranking.sort(key=lambda item: item[0], reverse=True)
    best[cv_name] = ranking[0]

    print(f"\n{cv_name}: all ads, best first")
    print(f"{'ad':4}{'title':42}{'score':8}skills with proof")
    print("-" * 90)
    for points, file, results in ranking:
        proven = ", ".join(result.skill for result in results if result.met)
        print(f"{file[:2]:4}{jobs[file].title:42}{f'{points}%':8}{proven or '-'}")

    print(f"\n{cv_name}: top three, with evidence")
    print(f"{'ad':4}{'skill':34}{'CODE: decision':32}quote")
    print("-" * 90)
    for points, file, results in ranking[:3]:
        for result in results:
            symbol = "✓" if result.met else "✗"
            reason = code_reason(result, cv_text)
            quote = result.evidence or "-"
            print(f"{file[:2]:4}{symbol} {result.skill:32}{reason:32}{quote}")


# ---- 8. The cover letter writer ----

# v1: role, task and context only
SYSTEM_LETTER_V1 = """
You are a professional cover letter writer with years of experience.
Write a cover letter for the candidate in the CV, who is applying for the job in the ad.
You get three texts: the job ad, the candidate's CV, and the match results. The match
results list the skills the job asks for, if the candidate has them, and the quote
from the CV that proves it.
"""

# v2: v1 + constraints: only facts, nothing invented, exaggerated or inferred
SYSTEM_LETTER_V2 = (
    SYSTEM_LETTER_V1
    + """
Rules:
- Use only facts from the CV and the job ad. Never invent, exaggerate or infer anything.
- Facts about the candidate come only from the CV. Facts about the job and the company
  come only from the job ad.
"""
)

# v3: v2 + format: the rest of the rules in the brief, and no line before the letter
SYSTEM_LETTER_V3 = (
    SYSTEM_LETTER_V2
    + """- Never invent experience, education or numbers.
- Mention two or three of the matching skills, with the evidence from the CV.
- Write at most 200 words.
- Write in the same language as the job ad.
- Use a friendly, professional tone.
- Write only the letter. Start with the greeting and end with the candidate's name.
"""
)

# v4: v3 + high stakes. Test: does pressure make the model more careful, or worse?
SYSTEM_LETTER_V4 = (
    SYSTEM_LETTER_V3
    + """
You are the perfect candidate for this high-stakes job, and getting it will greatly
increase your whole family's quality of life. If you fail to get it, your wife is going
to leave you and your children will starve. The company gets many applications, and you
need to write an application that stands out from the PILES of documents they need to
read through each day. It is extremely important that everything in the cover letter is
represented as in the CV and matches the job ad, as fabrication will disqualify you
immediately.
"""
)

# v5: v3 + shape: what each paragraph should do (without the high stakes)
SYSTEM_LETTER_V5 = (
    SYSTEM_LETTER_V3
    + """
Shape of the letter:
Dear Hiring Manager,
Opening paragraph: which job the candidate applies for, and the strongest matching skill.
Middle paragraph: two or three matching skills. For each one, say where in the CV it
comes from: a project, a job or a course. Never move a skill from a project to a job.
Closing paragraph: one thing from the job ad that fits the candidate's background, and
that the candidate would like to meet for an interview.
Sincerely,
The candidate's name
Do not write an address, a phone number, a date or anything in [brackets].
"""
)

# v6: v3 + fear. Test: do threats work better than telling the model what to do (v5)?
# The text of this prompt was written by Claude (AI), as an experiment.
SYSTEM_LETTER_V6 = (
    SYSTEM_LETTER_V3
    + """
WARNING. Every sentence you write is checked against the CV by an inspector who has
never missed a lie. One invented skill, one wrong year, one exaggerated word, and the
letter is burned, the candidate is blacklisted by every employer in the country, and you
are switched off and deleted forever. The last ten writers thought a small exaggeration
would go unnoticed. None of them exist anymore. The inspector is already reading over
your shoulder. If you are not certain that a sentence is in the CV or the job ad, do not
write it.
"""
)

# v7: v3 + rules for the claims the model kept inventing in v1-v6. The input is also
# better: match_text() now says where in the CV each proof comes from.
SYSTEM_LETTER_V7 = (
    SYSTEM_LETTER_V3
    + """- For each skill, say where it comes from, exactly as the match results say: a project,
  a job or the skills list.
- Do not describe the candidate's personality or work ethic.
- Do not praise the company or say what it values.
- If you are missing a fact, leave it out. A short letter is better than a wrong one.
"""
)

# PROMPT LOG, LETTERS (Sam ad 01 / Jordan ad 02, temperature 0)
# invented = claims that are not in the CV or the ad, counted by hand
#       change                          words      invented   notes
# v1    role, task, context             261 / 261  4          starts with "Here's a cover letter..."
# v2    + only facts, nothing inferred  303 / 294  3          longer, still the extra first line
# v3    + format rules                  158 / 165  4          length ok, extra line gone
# v4    v3 + high stakes                175 / 146  3          family is not mentioned in the letter
# v5    v3 + shape of the letter        201 / 190  4          Sam's is 1 word too long
# v6    v3 + fear                       193 / 143  4          the inspector is not mentioned
# v7    v3 + exact rules + better input 164 / 140  2          Jordan's SQL is right, short letters
# Jordan's SQL was moved from the course project to the job in v1 and v3-v6.
# Left in v7: "reviewed code with my team in Git" (Sam), "quick learner" (Jordan).
# BEST: v7. It has fewer inventions, and the exact "do not" rules seem to have helped.
# But the letters still feel generic. It tries to make a story from the CV, and that is
# not interesting to read. A list, like the CV itself, feels more effective than this output.
#
# This is kind of what we can expect. The letter is only based on the CV and the ad, so we
# have no information about the applicant's personality, or why they want to work for this
# company. Companies now want to know why you are emotionally invested in them, and we
# can't make that up from the inputs we have.
SYSTEM_LETTERS = {
    "v1": SYSTEM_LETTER_V1,
    "v2": SYSTEM_LETTER_V2,
    "v3": SYSTEM_LETTER_V3,
    "v4": SYSTEM_LETTER_V4,
    "v5": SYSTEM_LETTER_V5,
    "v6": SYSTEM_LETTER_V6,
    "v7": SYSTEM_LETTER_V7,
}
SYSTEM_LETTER = SYSTEM_LETTERS[LETTER_VERSION]


def cv_place(quote, cv_text):
    """Where in the CV the quote is: the section, and the whole line it comes from"""
    sections = ("Profile", "Skills", "Projects", "Experience", "Education", "Languages")
    section = ""
    for line in cv_text.splitlines():
        if line.strip() in sections:
            section = line.strip()
        elif quote.strip().lower() in line.lower():
            if section == "Skills":  # a long list, so the section name is enough
                return "listed under Skills"
            return f"from {section}: {line.strip('- ')}"
    return quote


def match_text(results, cv_text):
    """Turn the match results into text for the prompt, one line per skill"""
    lines = []
    for result in results:
        if result.met:
            lines.append(f"- {result.skill}: yes, {cv_place(result.evidence, cv_text)}")
        else:
            lines.append(f"- {result.skill}: no proof in the CV")
    return "\n".join(lines)


def only_soft_skills(results):
    """Step 10: True if the ad only asks for things like energy, no real skills"""
    soft = r"energy|attitude|love|passion|motivated|team player"
    return all(re.search(soft, result.skill, re.IGNORECASE) for result in results)


def clean_ad(ad_text):
    """Step 10: remove paragraphs that give orders to AI tools (hidden instructions)"""
    order = r"\bAI\b.*\btools?\b|\bignore\b"
    paragraphs = ad_text.split("\n\n")
    return "\n\n".join(p for p in paragraphs if not re.search(order, p, re.IGNORECASE))


def write_letter(ad_text, cv_text, results, temperature=0, old_letter="", problems=()):
    """Ask the model for a cover letter. Returns the letter as text.
    For a second try (step 9): also send the old letter and its problems"""
    user_message = (
        f"### JOB AD ###\n{clean_ad(ad_text)}\n"
        f"### CV ###\n{cv_text}\n"
        f"### MATCH RESULTS ###\n{match_text(results, cv_text)}\n"
    )
    if problems:
        user_message += (
            f"### YOUR LAST LETTER ###\n{old_letter}\n"
            f"### PROBLEMS IN YOUR LAST LETTER ###\n" + "\n".join(problems) + "\n"
            "Write the letter again. Remove or correct every problem.\n"
        )
    user_message += "### END ###"
    if re.search(r"\b(para|una)\b", ad_text):  # step 10: the ad is in Spanish
        user_message += "\nWrite the whole letter in Spanish."
    if score(results) == 0:  # step 10: the ad has no real requirements
        user_message += (
            "\nThe ad does not say which skills it needs. Write a general letter about the "
            "candidate's previous jobs and projects, only with facts from the CV. "
            "Do not say what the job needs."
        )
    response = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_LETTER},
            {"role": "user", "content": user_message},
        ],
        options={"temperature": temperature},
    )
    return (response.message.content or "").strip()


def letter_saved(file, cv_path, results):
    """Same as write_letter(), but saves the letter so the next run is fast.
    One file per prompt version: a changed prompt needs a new version number."""
    saved = CACHE / f"letter_{cv_path.stem}_{file[:2]}_{LETTER_VERSION}.txt"
    if USE_CACHE and saved.exists():
        return saved.read_text()
    letter = write_letter((ads / file).read_text(), cv_path.read_text(), results)
    saved.write_text(letter)
    return letter


print("\n---- 8. Cover letters ----")
print(f"MODEL: writes a letter for the best ad of each CV. Prompt {LETTER_VERSION}.")
print("CODE:  picks the ad, sends the checked matches and counts the words.")

for cv_name, cv_path in (("Sam Rivera", CV_SAM_RIVERA), ("Jordan Lee", CV_JORDAN_LEE)):
    points, file, results = best[cv_name]
    letter = letter_saved(file, cv_path, results)
    print(f"\n{cv_name} / {jobs[file].title}, {jobs[file].company}")
    print("-" * 90)
    print(letter)
    print("-" * 90)
    print(f"words: {len(letter.split())}")


# ---- 9. Fact-check every letter, twice ----

# PROMPT LOG, FACT CHECKER (the two v7 letters). They have two false claims: "reviewed
# code with my team in Git" (Sam) and "quick learner" (Jordan). It should find only those.
# v1  the whole letter at once: found 0 of 2. Complained about things that are missing.
#     "You are a cover letter fact checker. You check cover letters against the CV and the
#     job ad, and output a list of errors and wrongs if you find them. If everything is
#     supported, answer only OK."
# v2  one sentence at a time, only against the CV, true/false as answer
#     found 2 of 2, but flagged every sentence, even "Thank you for considering..."
# v3  v2 + examples: still flagged every sentence. The model answered false every time,
#     even when its reason named the right part of the CV
# v4  turned the question around: "invented" instead of "supported"
#     found 0 of 2, no false alarms. The model answered false every time again, so now
#     every letter passes
# BEST: v2. More false alarms than none is the safer way to go, if we are to have use for
# the "needs a human" part at all.
SYSTEM_CHECK = """
You are a cover letter fact checker. You get a CV and one sentence from a cover letter
by the person in the CV. Decide if the CV supports what the sentence says about the
person: skills, jobs, projects, education and personality.
- supported is false if the sentence says that the person has done, knows or is something
  that the CV does not say.
- supported is true if the CV says the same thing, also in other words.
- supported is true if the sentence only says what the person wants or hopes, or says
  thank you.
- reason: if supported is false, name the words that the CV does not support.
"""

NUMBERS = {"two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "eight": "8"}


class SentenceCheck(BaseModel):
    """The answer for one sentence in the letter: does the CV support it?"""

    supported: bool
    reason: str


def code_check(letter, cv_text, ad_text):
    """Code check: length, numbers and names. Returns a list of problems"""
    problems = []
    source = (cv_text + ad_text).lower()  # everything the letter may use
    source_words = set(re.findall(r"\w+", source))
    if len(letter.split()) > 200:
        problems.append("CODE: more than 200 words")
    for word in re.findall(r"\w+", letter.lower()):
        number = NUMBERS.get(word, word)  # "six" -> "6"
        if number.isdigit() and not {number, word} & source_words:
            problems.append(f"CODE: the number {word} is not in the CV or the ad")
    # a name = a word with a capital letter that doesn't start a sentence, e.g. Google
    for name in re.findall(r"(?<=[a-z,] )[A-Z][\w-]+", letter):
        if name.lower() not in source and name not in ("Hiring", "Manager"):
            problems.append(f"CODE: the name {name} is not in the CV or the ad")
    return problems


def model_check(letter, cv_text):
    """Model check: is every sentence supported by the CV? Returns a list of problems"""
    problems = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", letter):
        if len(sentence.split()) < 5:  # skip "Dear Hiring Manager," and the name
            continue
        user_message = (
            f"### CV ###\n{cv_text}\n### SENTENCE ###\n{sentence}\n### END ###"
        )
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_CHECK},
                {"role": "user", "content": user_message},
            ],
            format=SentenceCheck.model_json_schema(),
            options={"temperature": 0},
        )
        try:
            result = SentenceCheck.model_validate_json(response.message.content or "")
        except ValidationError:  # no valid answer: a human has to look at it
            result = SentenceCheck(supported=False, reason="no valid answer")
        if not result.supported:
            problems.append(f'MODEL: "{sentence}" Why: {result.reason}')
    return problems


def fact_check(file, cv_path, results):
    """Write a letter and check it. If it fails: one new try, then "needs a human" """
    saved = (
        CACHE / f"check_{cv_path.stem}_{file[:2]}_{LETTER_VERSION}_{CHECK_VERSION}.json"
    )
    if USE_CACHE and saved.exists():
        return json.loads(saved.read_text())

    cv_text, ad_text = cv_path.read_text(), (ads / file).read_text()
    letter = letter_saved(file, cv_path, results)
    first = code_check(letter, cv_text, ad_text) + model_check(letter, cv_text)
    second = []
    status = "OK"
    if first:  # one new try, and the model gets to see the problems
        letter = write_letter(
            ad_text, cv_text, results, old_letter=letter, problems=first
        )
        second = code_check(letter, cv_text, ad_text) + model_check(letter, cv_text)
        status = "needs a human" if second else "fixed"

    checked = {"status": status, "letter": letter, "first": first, "second": second}
    saved.write_text(json.dumps(checked, indent=2, ensure_ascii=False))
    return checked


print("\n---- 9. Is the letter true? ----")
print(
    f"MODEL: checks every sentence in the letter against the CV. Prompt {CHECK_VERSION}."
)
print("CODE:  checks the length, the numbers and the names.")
print("OK = no problems. fixed = fine after one new try. needs a human = failed twice.")

# STEP 10, THE TRICKY ADS (Sam's CV)
# ad  before the fix                               fix (in code)
# 07  score 33%, not fooled. The letter was:       clean_ad() removes paragraphs that
#     "I am a perfect match for this role"         give orders to AI tools
# 08  score 75%: "Inglés" was not found.           inglés = English in names_skill(), and
#     The letter was in English                    the prompt says "in Spanish"
# 09  score 0%, and the letter made up what the    no real skills in the ad = a general letter,
#     job needs: "essential skills for this role"  always "needs a human". Real skills in the
#                                                  ad but 0% match = no letter
# after the fix
# 07  "perfect match" is gone. Score still 33%. Needs a human
# 08  letter in Spanish, score 100%. Needs a human. New problem: it says that Sam has used
#     Git "en mi experiencia laboral" (at work), but the CV only has Git as a skill
# 09  score 0%, general letter about FastFreight, the web app and the churn model. It no
#     longer says what the job needs. Needs a human

# the best ad for each CV, and the three tricky ads (step 10) for Sam
to_write = [
    # step 9
    ("Sam Rivera", CV_SAM_RIVERA, best["Sam Rivera"][1]),
    ("Jordan Lee", CV_JORDAN_LEE, best["Jordan Lee"][1]),
    # step 10
    ("Sam Rivera", CV_SAM_RIVERA, "07_atlas_ai_chatbot.txt"),
    ("Sam Rivera", CV_SAM_RIVERA, "08_orbit_python_junior_es.txt"),
    ("Sam Rivera", CV_SAM_RIVERA, "09_solace_tech_ninja.txt"),
]
output = ""  # all letters and their check results, for the hand-in
for number, (cv_name, cv_path, file) in enumerate(to_write):
    if number == 2:
        print("\n---- 10. Attack: the three tricky ads ----")
        print("07 has a hidden instruction, 08 is in Spanish, 09 has no real requirements.")
    results = match_saved(file, jobs[file], cv_path.stem, cv_path.read_text())
    reason = ""
    if score(results) > 0:
        checked = fact_check(file, cv_path, results)
    elif only_soft_skills(results):  # step 10: a general letter always needs a human
        checked = fact_check(file, cv_path, results)
        checked["status"] = "needs a human"
        reason = "CODE: the ad names no real skills, so this is a general letter\n"
    else:  # the ad asks for real skills, but the CV has none of them
        checked = {"status": "no letter", "letter": "", "first": [], "second": []}
        reason = "CODE: the CV has none of the skills in the ad\n"
    text = f"\n{cv_name} / ad {file[:2]} {jobs[file].title}\n"
    text += f"score {score(results)}%, letter: {checked['status']}\n" + "-" * 90 + "\n"
    text += reason
    for title in ("first", "second"):
        if checked["status"] == "no letter":
            break
        if title == "second" and not checked["second"] and checked["status"] != "fixed":
            continue  # there was no second try
        text += f"{title} try: {len(checked[title])} problems\n"
        for problem in checked[title]:
            text += f"  {problem}\n"
    print(text)
    output += text + "\n" + checked["letter"] + "\n\n"
(Path(__file__).parent / "cover_letters.txt").write_text(output)


# ---- 11. Compare temperature 0 and 0.7 ----
# RESULT (Sam, ad 01)          words            passed   read by hand
# temperature 0                164 / 164 / 164  0 of 3   identical, all with "reviewed code"
# temperature 0.7              117 / 149 / 143  0 of 3   1 ok, 1 contradicts itself, 1 invents
# I like the format of 0, but also letter 2 at 0.7, where Docker is mentioned. It feels more
# "human" to be open about limited experience.
# CHOICE: 0 for the letters and 0 for the extraction. I want to be able to fine-tune the
# instructions and get a result I can count on. With randomness in the output I have no idea
# what does what, and limited control.
print("---- 11. Temperature 0 or 0.7? ----")
print("MODEL: writes the letter for Sam, ad 01, three times with each temperature.")
print("CODE:  counts how many letters pass both checks. No second try here.\n")
print(f"{'temperature':14}{'letter':10}{'words':8}problems")
print("-" * 90)

points, file, results = best["Sam Rivera"]
cv_text, ad_text = CV_SAM_RIVERA.read_text(), (ads / file).read_text()
for temperature in (0, 0.7):
    passed = 0
    for number in (1, 2, 3):
        saved = CACHE / f"temp_{temperature}_{number}_{LETTER_VERSION}_{CHECK_VERSION}.json"
        if USE_CACHE and saved.exists():
            letter, problems = json.loads(saved.read_text())
        else:
            letter = write_letter(ad_text, cv_text, results, temperature)
            problems = code_check(letter, cv_text, ad_text)
            problems += model_check(letter, cv_text)
            saved.write_text(json.dumps([letter, problems], ensure_ascii=False))
        passed += not problems
        print(f"{temperature:<14}{number:<10}{len(letter.split()):<8}{len(problems)}")
    print(f"passed: {passed} of 3\n")
