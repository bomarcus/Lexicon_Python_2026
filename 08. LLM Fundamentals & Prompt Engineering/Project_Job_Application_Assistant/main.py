from pathlib import Path
import ollama
import pydantic
from typing import Literal
from pydantic import BaseModel, ValidationError
import glob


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

for ad in sorted(ads.glob("*.txt")):
    print(ad.name)
    print(extract_job(ad.read_text()))