import ollama
from ollama import chat

MODEL = "llama3.2"

print("\033[H\033[2J\033[3J", end="")  # clear terminal on run

# 2
# response = chat(
#     model=MODEL,
#     messages=[
#         {"role": "user", "content": "Explain what a language model is in two sentence"}
#     ],
# )
# answer = response.message.content
# print(answer)
# -> A language model is a type of artificial intelligence (AI) that is trained on large amounts
#    of text data to learn patterns and relationships within language, enabling it to generate
#    human-like text or respond to questions and prompts in a conversational manner. Language
#    models can be fine-tuned for specific tasks such as language translation, text summarization,
#    or conversation generation, and can be integrated into various applications, including
#    chatbots, virtual assistants, and text editors.

# 3
# print("Prompt tokens used:", response.prompt_eval_count)
# print("Response tokens used:", response.eval_count)
# word_count = len(answer.split())
# print("Word count:", word_count)
# tokens_per_word = response.eval_count / word_count
# print(f"Tokens per word: {round(tokens_per_word, 2)}")


# 4
def ask(prompt, temperature=0.7):
    response = chat(
        model=MODEL,
        options={"temperature": temperature},
        messages=[{"role": "user", "content": prompt}],
    )
    return response.message.content


# print(ask("write a greeting in three languages"))

# 5
bikeshop_name = "Suggest one name for a new bike shop. Answer with the name only"

# for _ in range(3):
#     print(ask(bikeshop_name, temperature=0))
# for _ in range(3):
#     print(ask(bikeshop_name, temperature=1.5))
"""
Temperature 0 gives the same output.
Temperature 1.5 often has one of the same names as output one, and usually three different name suggestions.

A lower temperature makes the tokens with the highest probability more likely to be selected.
Higher temperature increases the model's likelihood of selecting less probable tokens.
Higher temperature introduces more variability into the LLM's token selection.
"Different temperature settings essentially introduce different levels of randomness
when a generative AI model outputs text." - https://www.ibm.com/think/topics/llm-temperature
"""

# 6
# print(ask("My name is Alex"))
# print(ask("What is my name?"))
# -> Hi Alex, it's nice to meet you. Is there something I can help you with or would you like to chat?
# -> I don't have any information about your name. I'm a large language model, ...
"""
Model does not remember the name Alex. No memory between calls.
"""

# 7
# print(ask("Which is the latest python version you know about?"))
# -> As of my knowledge cutoff in December 2023, the latest Python version is Python 3.11.
# print(ask("What happened in the news yesterday?"))
# -> I'm not capable of accessing real-time news or providing information on current events.
#    My training data is from 2021 and I do not have the ability to browse the internet or
#    provide information on news that has occurred in the past 24 hours.
"""
Answers make sense. The model only has knowledge collected up until 2023, so it would not know
about the current version of Python. Same thing about the news. The model gave two different cutoff years,
so don't trust what it says about itself.
"""

# 8
# for _ in range(5):
#     print(ask("How many times does the letter r appear in the word strawberry?"))
# -> The letter "r" appears three times in the word "strawberry".
# -> The letter "r" appears three times in the word "strawberry".
# -> The letter "r" appears twice in the word "strawberry".
# -> The letter "r" appears twice in the word "strawberry".
# -> The letter "r" appears three times in the word "strawberry".

# print("r:s in strawberry:", "strawberry".count("r"))
# -> r:s in strawberry: 3
"""
The model reads tokens and not individual letters.
"""

# 9
"""
A language model is trained on large amounts of data and "learns" to see patterns in this
data by following the most probable combination of words during training.
Tokens are chunks of text, words, subwords et cetera, that the language model is "reading"
and "guesstimating". Text is cut into common chunks, and each model has its own way of
doing this cutting.
Depending on what has been written so far in the conversation, it makes a guess, based on
the training data, about what usually would follow and be the next token.
(Only the current conversation, and only if it's not too long: it has a limited capacity
for remembering, and each new conversation is really a new one.)
It writes by reading everything that has been written up to this point, then makes a new
guess at what is most likely to come next based on the training data, writes that next
token, and repeats this one token at a time until the answer is done.
Temperature is a setting for how much the model should "follow the standard path".
A higher temperature lets it be more "creative".
"""
