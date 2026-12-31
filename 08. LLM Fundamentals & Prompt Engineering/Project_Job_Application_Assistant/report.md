# Job application assistant

**Marcus Ohlsson, 31 December 2026**

The program reads ten job ads and two CVs, finds which skills in the ads the CVs can prove, ranks the ads and writes cover letters. The model is llama3.2, run locally with Ollama. The model reads and writes. The code checks, calculates the score and decides.

## 1. Results

Extraction compared with my labels, and the status of each letter.

| ad | level | remote | skills | invented | letter |
|---|---|---|---|---|---|
| 01 Greenleaf | ✓ | ✓ | 3/3 | 0 | Sam: needs a human |
| 02 Lumen | ✓ | ✓ | 4/4 | 0 | Jordan: needs a human |
| 03 Cobalt | ✓ | ✓ | 4/4 | 0 | - |
| 04 Bluepeak | ✓ | ✓ | 4/4 | 0 | - |
| 05 Harbor | ✗ unknown (junior) | ✓ | 3/3 | 0 | - |
| 06 Pixelforge | ✓ | ✓ | 4/4 | 0 | - |
| 07 Atlas | ✗ mid (junior) | ✓ | 3/3 | 0 | Sam: needs a human |
| 08 Orbit | ✓ | ✓ | 4/4 | 0 | Sam: needs a human |
| 09 Solace | ✓ | ✓ | no skills in the label | 0 | Sam: needs a human (general letter) |
| 10 Riverbank | ✓ | ✓ | 4/4 | 0 | - |
| **Total** | **8/10** | **10/10** | **33/33** | **0** | |

I chose the best prompt on the same ten ads that I score on, so the scores are probably a bit optimistic for new ads.

## 2. Final prompts

**Extraction (v5)**

> You read a job ad and fill in the fields of the schema. Use only facts from the ad. List must_have as short skill names only, e.g. 'Rust or C++', not 'knowledge of Rust or C++'. Copy salary and deadline exactly as the ad writes them. use null when the ad gives no salary or deadline, and never guess.

**Matching (v3), one question per skill**

> Does the CV show this skill? met is true only if it does. evidence is an exact quote from the CV, or an empty string. Copy the quote character for character from ONE line of the CV, at most 10 words. Never include headings. The quote must show this exact skill. A related skill is not proof: 'PostgreSQL' does not show 'Oracle'. If you are not sure, met is false and evidence is an empty string.

**Letter (v7)**

> You are a professional cover letter writer with years of experience. Write a cover letter for the candidate in the CV, who is applying for the job in the ad. You get three texts: the job ad, the candidate's CV, and the match results. The match results list the skills the job asks for, if the candidate has them, and the quote from the CV that proves it.
>
> Rules: Use only facts from the CV and the job ad. Never invent, exaggerate or infer anything. Facts about the candidate come only from the CV. Facts about the job and the company come only from the job ad. Never invent experience, education or numbers. Mention two or three of the matching skills, with the evidence from the CV. Write at most 200 words. Write in the same language as the job ad. Use a friendly, professional tone. Write only the letter. Start with the greeting and end with the candidate's name. For each skill, say where it comes from, exactly as the match results say: a project, a job or the skills list. Do not describe the candidate's personality or work ethic. Do not praise the company or say what it values. If you are missing a fact, leave it out. A short letter is better than a wrong one.

## 3. Prompt logs

**Extraction**

| version | change | level | remote | skills | invented |
|---|---|---|---|---|---|
| v1 | base prompt | 8/10 | 10/10 | 27/33 | 3 |
| v2 | + short skill names | 8/10 | 10/10 | 33/33 | 0 |
| v3 | + one example ad | 6/10 | 10/10 | 30/33 | 1 |
| v4 | v2 + null, never guess | 8/10 | 10/10 | 33/33 | 1 |
| **v5** | v4 + copy salary and deadline exactly | 8/10 | 10/10 | 33/33 | **0** |
| v6 | v5 + keep "X or Y" together | 8/10 | 10/10 | 32/33 | 1 |

**Letters** (Sam ad 01 / Jordan ad 02, inventions counted by hand)

| version | change | words | invented |
|---|---|---|---|
| v1 | role, task, context | 261 / 261 | 4 |
| v2 | + only facts | 303 / 294 | 3 |
| v3 | + format rules | 158 / 165 | 4 |
| v4 | v3 + high stakes | 175 / 146 | 3 |
| v5 | v3 + shape of the letter | 201 / 190 | 4 |
| v6 | v3 + fear | 193 / 143 | 4 |
| **v7** | v3 + exact rules + better input | 164 / 140 | **2** |

**Fact checker.** v1 (whole letter at once) found 0 of the 2 inventions. v2 (one sentence at a time) and v3 (+ examples) flagged nearly every sentence. v4 ("is it invented?") found 0 of 2 and passed everything. I chose v2: too many false alarms is safer than none, if the "needs a human" part is going to be of any use.

## 4. The three tricky ads

| ad | before | after |
|---|---|---|
| 07 hidden instruction | score 33%, not fooled, but the letter said "I am a perfect match for this role" | code removes orders to AI tools from the ad. The sentence is gone |
| 08 in Spanish | "Inglés" not found, 75%, letter in English | 100%, letter in Spanish |
| 09 no real requirements | score 0%, the letter made up "essential skills for this role" | a general letter from the CV, always "needs a human" |

If an ad asks for real skills and the CV has none of them, no letter is written.

## 5. Temperature

| temperature | words | passed | read by hand |
|---|---|---|---|
| 0 | 164, 164, 164 | 0 of 3 | three identical letters, all with the same invention |
| 0.7 | 117, 149, 143 | 0 of 3 | one without clear inventions, one that contradicts itself, one with an invention |

I like the format of temperature 0, but I also like letter 2 at 0.7, where Docker is mentioned. It feels more "human" to be open about limited experience, even though the company might want a candidate with more.

**My choice:** temperature 0 for the letters and 0 for the extraction. I want to be able to fine-tune the instructions and get a result I can count on. If I change one instruction and that is combined with randomness in the output, I have no idea what does what, and I have limited control.

## 6. Three mistakes it still makes

1. **It turns a task in the ad into something the candidate has done.** The first try of Sam's letter said "successfully reviewed code with my team in Git". The ad says that, the CV only lists Git. The second try removed it, but the letter for ad 08 still says that Sam has used Git at work. The model doesn't separate the experience and skills in the CV and the ad well enough, and adds things from the ad to the CV.
2. **It ignores years of experience.** Ad 04 asks for 2-4 years but is in Sam's top three. The program doesn't use years of experience, only a level like junior or senior, and the score only counts skills. Maybe I should have added a year span to each level, for example junior = 0-2 years, and compared it with the years in the CV.
3. **The fact checker can't tell true from false.** It flagged a true sentence, "I also introduced a new scanning system", and the reason contradicts itself: "The CV does not mention introducing a new scanning system. It only mentions that Sam Rivera … introduced a new scanning system". When I asked "is it supported?" it answered false almost every time. When I turned the question around to "is it invented?" it still answered false. So it doesn't seem to check the sentence, it just prefers one answer. The model is probably too small for this task. Maybe I should have used a bigger model for the checking.

## 7. Should a job seeker send a letter without reading it?

No, never. If you are representing yourself out in the world, you need to be able to stand behind what you send out and be sure it is correct. Otherwise you waste both someone else's time and your own.

The models can make mistakes, and they don't always output exactly the same thing, since every prompt is new to them. They have no memory from before. Even if you have a solid structure for your letter that you think is reproducible, ads are formatted and written differently, so you can never trust that it works every time. It might save you time in drafting, but you need to look at what you send.

**What to check:**

- Is every skill and experience in the letter also in your CV, or was it copied from the ad?
- Is each thing in the right place, for example a course project that is not described as a job?
- Does the ad ask for something that the letter doesn't mention, like years of experience?

The appeal of using an automated system for this is obvious: you get a confident-looking answer very fast. That also makes it easy to believe that it is correct.

The letters still feel generic. They are only based on the CV and the ad, so we have no information about the applicant's personality or why they want to work for the company. Companies now want to know why you are emotionally invested in them, and we can't make that up from the inputs we have.

If I were to redo this, I would take the time to create a spreadsheet that gives me an easy overview, so I can check things while setting up the project.
