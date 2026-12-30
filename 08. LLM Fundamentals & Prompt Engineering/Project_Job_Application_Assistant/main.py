from pathlib import Path
import ollama
import pydantic
from typing import Literal
from pydantic import BaseModel, ValidationError
import pandas as pd
import re

print("\033[H\033[2J\033[3J", end="")  # clear terminal on run
# print(f" pydantic: {pydantic.__version__}")
MODEL = "llama3.2"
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

JOB_VERSION = "v5"  # which version to run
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
USE_CACHE = True  # if false ask model again
CACHE = Path(__file__).parent / "CACHE"


print("JOB APPLICATION ASSISTANT")
print(
    "Reads 10 job ads and 2 CVs, and matches them. The model answers, the code checks."
)

print("\n---- 1-2. Read the job ads ----")
print(
    f"{MODEL} turns each ad into fixed fields (title, level, skills...). Prompt {JOB_VERSION}."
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
print("Each ad is compared with the right answers in job_labels.csv.")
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
print("Counts salaries, deadlines and skills that are not in the ad. Goal: 0.")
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

PROFILE_VERSION = "v4"  # which version to run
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


sam = extract_profile(CV_SAM_RIVERA.read_text())
jordan = extract_profile(CV_JORDAN_LEE.read_text())


print("\n---- 5. Read the CVs ----")
print(f"The model turns each CV into a profile. Prompt {PROFILE_VERSION}.")
print("The numbers show how many items it found.\n")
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

MATCH_VERSION = "v3"  # which version to run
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
    for option in skill.split(" or "):
        # \b = whole words only, so "R" doesn't match inside "REST"
        if re.search(rf"\b{re.escape(option)}\b", evidence, re.IGNORECASE):
            return True
    return False


def check_evidence(result, cv_text):
    """Code check: met only counts if the quote is really in the CV"""

    named = names_skill(result.skill, result.evidence)
    found = result.evidence != "" and result.evidence.lower() in cv_text.lower()

    if result.met and not (found and named):
        result.met = False
    return result


def match(job, cv_text):
    results = []
    for skill in job.must_have:
        result = match_skill(skill, cv_text)
        if result is None:
            result = MatchSkill(skill=skill, met=False, evidence="")
        result.skill = skill
        results.append(check_evidence(result, cv_text))
    return results


print("\n---- 6. Does the CV show the skill? ----")
print("The model must give a quote from the CV as proof. The code says no if the quote")
print("is not in the CV, or does not name the skill.")
print("✓ = the CV shows it, ✗ = no proof.")
sam_cv = CV_SAM_RIVERA.read_text()

# test on two ads: 01 fits Sam (should be ✓), 03 does not (should be ✗)
for file in ("01_greenleaf_junior_python.txt", "03_cobalt_senior_backend.txt"):
    job = jobs[file]
    print(f"\nSam Rivera / {job.title}, {job.company}")
    print(f"{'skill':34}why")
    print("-" * 90)
    for result in match(job, sam_cv):
        if result.met:
            reason = f"proof: {result.evidence}"
        elif result.evidence:  # the model gave a quote, but the code did not accept it
            reason = f"code rejected the quote: {result.evidence}"
        else:
            reason = "the model found nothing in the CV"
        symbol = "✓" if result.met else "✗"
        print(f"{symbol} {result.skill:32}{reason}")
