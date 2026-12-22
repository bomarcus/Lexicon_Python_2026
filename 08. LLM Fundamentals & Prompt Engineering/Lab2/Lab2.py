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
print("1a.")
print(ask("Write about bikes."))
print()
print("1b.")
print(
    ask(
        "Output a list of three popular bike colours for kids 10 years old. One sentence per line."
    )
)
"""
By not specifying the expected output format, length or anything other than "write about bikes",
we get an answer based on the model's training and tuning data, and the temperature setting
decides how strictly the model follows it.

Answer 1b gives as many sentences as we asked for, keeps the theme and the list length,
so we can use it as is, as long as the information in it is correct.
"""
