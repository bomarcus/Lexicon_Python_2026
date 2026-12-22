from pathlib import Path
import ollama

MODEL = "llama3.2"
DATA = Path(__file__).parent

print("\033[H\033[2J\033[3J", end="")  # clear terminal on run


def ask(prompt, system=None, temperature=0.7):
    """Send one prompt to the model and return the answer as text"""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = ollama.chat(
        model=MODEL, messages=messages, options={"temperature": temperature}
    )
    return response.message.content


# 1
# print("1a.")
# print(ask("Write about bikes."))
# print()
# print("1b.")
# print(
#     ask(
#         "Output a list of three popular bike colours for kids 10 years old. One sentence per line."
#     )
# )
# """
# By not specifying the expected output format, length or anything other than "write about bikes",
# we get an answer based on the model's training and tuning data, and the temperature setting
# decides how strictly the model follows it.

# Answer 1b gives as many sentences as we asked for, keeps the theme and the list length,
# so we can use it as is, as long as the information in it is correct.
# """

# 2
print("2a.")
print(ask("Can I rent a bike for my 10-year-old?"))
print()
print("2b.")
print(
    ask(
        "Can I rent a bike for my 10-year-old?",
        system="You are a friendly support agent for Brightline Bikes, a bike rental shop. Answer in at most 2 sentences.",
    )
)
"""
- The first answer focuses more on "what to think about before going to the bike rental place",
  while the second answer clearly is the bike rental place.
- The second answer gets a clear "sender" through the use of "we" (the bike shop from the
  system prompt) and mentions the shop's knowledgeable staff.
- The overall length of the output is much shorter.
- It also says that helmet rental is offered, which sounds like business sense (an upsell).
- But the model knows nothing about Brightline Bikes. It makes details like the helmet rental
  and the staff up, by inferring from what similar shops in its training data say.
  The system prompt changes the style, not the facts.
"""
