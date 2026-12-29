from pathlib import Path
import ollama
import pydantic
from typing import Literal
from pydantic import BaseModel, ValidationError
import pandas as pd


print("\033[H\033[2J\033[3J", end="")  # clear terminal on run
# print(f" pydantic: {pydantic.__version__}")
MODEL = "llama3.2"
DATA = Path(__file__).parent / "data"


class JobAd(BaseModel):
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
SYSTEM_JOB = "You read a job ad and fill in the fields of the schema. Use only facts from the ad."
# PROMPT LOG (step 3), score = level / remote / must-have skills found
# v1 (2026-12-29): base prompt above
#    -> level 8/10  remote 10/10  skills 27/33
#    misses: 03 0/4 (model wrote long phrases, "knowledge of Java or Go"),
#            05 level unknown vs junior, 07 level mid vs junior


def extract_job(text):
    """Send one job ad to the model and return it as a JobAd"""
    for attempt in range(2):
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_JOB},
                {"role": "user", "content": f"### JOB AD ###\n{text}\n### END ###"},
            ],
            format=JobAd.model_json_schema(),
            options={"temperature": 0},
        )
        try:
            return JobAd.model_validate_json(response.message.content)
        except ValidationError as e:
            print(f" try{attempt} failed")
            print(e.errors())
    return None


# loop over ads
ads = DATA / "job_ads"
jobs = {}


print("Extracting job ads")
for ad in sorted(ads.glob("*.txt")):
    print(f"  {ad.name} ...", end=" ", flush=True)
    job = extract_job(ad.read_text())
    print("done")
    jobs[ad.name] = job
    if job is None:
        print(ad.name, "extraction failed")
    # else:
    #     print(job.model_dump_json(indent=2))


# compare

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


for row in labels.itertuples():
    job = jobs.get(row.file)
    if job is None:
        results.append({"ad": row.file[:2], "level": "extraction failed"})
        continue
    if job.level == row.level:
        level_points += 1
    if job.remote == row.remote:
        remote_points += 1
    wanted = str(row.must_have).split(";") if row.must_have else []
    skills = [item.lower() for item in job.must_have]

    found = 0
    missing = []
    for item in wanted:
        options = [item.lower()] + item.lower().split(" or ")
        if any(option in skills for option in options):
            found += 1
        else:
            missing.append(item)

    skills_found += found
    skills_total += len(wanted)
    results.append(
        {
            "ad": row.file[:2],
            "level": mark(job.level, row.level),
            "remote": mark(job.remote, row.remote),
            "skills": f"{found}/{len(wanted)}",
            "missing": ", ".join(missing),
        }
    )

print()
print("Score per ad (model / my label)")
print(f"{'ad':4}{'level':26}{'remote':22}{'skills':8}missing")
print("-" * 90)
for r in results:
    print(
        f"{r['ad']:4}{r.get('level', ''):26}{r.get('remote', ''):22}{r.get('skills', ''):8}{r.get('missing', '')}"
    )
print(
    f"\nTOTAL   level {level_points}/10   remote {remote_points}/10   skills {skills_found}/{skills_total}"
)
