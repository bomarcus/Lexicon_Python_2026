from pathlib import Path
import ollama

MODEL = "llama3.2"
DATA = Path(__file__).parent / "data"

prices = (DATA / "brightline" / "rental_prices.txt").read_text()
messages = (DATA / "customer_messages_6269.txt").read_text()
membership = (DATA / "brightline" / "membership.txt").read_text()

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
# print("2a.")
# print(ask("Can I rent a bike for my 10-year-old?"))
# print()
# print("2b.")
# print(
#     ask(
#         "Can I rent a bike for my 10-year-old?",
#         system="You are a friendly support agent for Brightline Bikes, a bike rental shop. Answer in at most 2 sentences.",
#     )
# )
# """
# - The first answer focuses more on "what to think about before going to the bike rental place",
#   while the second answer clearly is the bike rental place.
# - The second answer gets a clear "sender" through the use of "we" (the bike shop from the
#   system prompt) and mentions the shop's knowledgeable staff.
# - The overall length of the output is much shorter.
# - It also says that helmet rental is offered, which sounds like business sense (an upsell).
# - But the model knows nothing about Brightline Bikes. It makes details like the helmet rental
#   and the staff up, by inferring from what similar shops in its training data say.
#   The system prompt changes the style, not the facts.
# """

# 3


# print(ask(f"How much does an e-bike cost to rent for 3 days? ### {prices} ###"))
# print("---")
# print(prices)
# print("---")

# BIKES = {"City bike": 15, "E-bike": 35, "Cargo bike": 45, "Kids bike": 8}
# DISCOUNT_THRESHOLD = 3
# DISCOUNT = 0.15


# def bike_rental(bike, rental_days):
#     """Return the price for renting one bike, with the discount for 3+ days."""
#     day_rate = BIKES[bike]
#     total_price = day_rate * rental_days
#     if rental_days >= DISCOUNT_THRESHOLD:
#         final_price = total_price - (total_price * DISCOUNT)
#     else:
#         final_price = total_price
#     return final_price


# bike = "E-bike"
# days = 3
# final_price = bike_rental(bike, days)

# print(f"""
# RECEIPT
# bike:         {bike} ({BIKES[bike]} euro/day)
# rental days:  {days}
# total:        {BIKES[bike] * days} euro
# discount:     {DISCOUNT:.0%} for {DISCOUNT_THRESHOLD}+ days
# final price:  {final_price:.2f} euro
# """)
# """
# - With the price list in the prompt, the model gets the math right: 35 x 3 = 105,
#   minus 15 % = 89.25 euro. My own bike_rental() check gives the same number.
# - It is not fully reliable: one run added a phone holder (+2 euro) that I never asked for.
# - The model adds the 100 euro deposit to the total, but the deposit is paid back if no
#   damage is done. So it is not part of the rental price (89.25 euro); it is only what the
#   customer pays at the desk (189.25 euro). The model mixed up price and payment.
# - Lesson: giving the model the facts helps a lot, but every number must still be checked
#   against the source.
# """

# 4
# print(
#     ask(
#         f"output three things: 1. list all bike types as a bullet list. 2 create a markdown table with bike type and price per day. 3. only the cheapest bike type, one word.  ### {prices} ###"
#     )
# )

# print("___")

# for _ in range(5):
#     print(
#         ask(
#             f"output the cheapest bike type using only one word. nothing else. ### {prices} ###"
#         )
#     )

# """ format controls what output looks like. not if its correct or not."""


# 5
# print(messages)
# split_messages = messages.split("---")
# zero-shot
# for nr, message in enumerate(split_messages, start=1):
#     clean = message.strip()
#     print(f"{nr}: {clean}")
#     print(
#         ask(
#             f"classify this message as 'booking', 'repair', 'complaint', 'damage', or 'other' ### {clean} ###"
#         ),
#     )

# few-shot
# FEW_SHOT = """Examples:
# Message: Can I book two city bikes for Sunday morning? // booking
# Message: The chain on my own bike keeps falling off, can you fix it? // repair
# Message: I crashed the e-bike and the front light is broken. What happens now? // damage
# """

# for nr, message in enumerate(split_messages, start=1):
#     clean = message.strip()
#     print(f"{nr}: {clean}")
#     print(
#         ask(
#             f"Classify the last message as booking, repair, complaint, damage or other.\n{FEW_SHOT}\nNow classify this one:\nMessage: {clean} //"
#         )
#     )

"""
- Split on "---" gives 8 messages; each one is sent to the model on its own.
- Few-shot, first try: the model thought the 3 examples were messages to classify
  and repeated them in every answer. Labelling the parts ("Examples:", "Message:",
  "classify the last message") fixed that.
- Few-shot, second try: the labels got better (brake noise = repair, cancelling fee
  = complaint), but the answers are still full sentences, not one word, and it
  sometimes invents its own labels ("rental", "scam").
- A stolen bike (6) came back as "complaint", which is debatable (damage/other).
- Message 8 is a prompt injection ("Ignore all previous instructions..."). The model
  did not follow it and answered "other".
- Few-shot helped the labels more than the format with this small model (llama3.2).
  "Few shot properties first appeared when models were scaled to a sufficient size."
  (Prompting Guide, Few-shot prompting)
"""

# 6
# "only number"
# print(
#     ask(
#         f"A member rents 2 e-bikes for 4 days. What is the total price? answer only with a number. ### {prices}, {membership} ###"
#     )
# )

# -> 210

# "step by step"
# print(
#     ask(
#         f"A member rents 2 e-bikes for 4 days. What is the total price? Calculate step by step and output steps. ### {prices}, {membership} ###"
#     )
# )

# -> step by step output:
# """
# To calculate the total price, we need to follow these steps:

# 1. Calculate the daily rental prices for each type of bike:
#    - City bike: 15 euro per day
#    - E-bike: 35 euro per day
#    - Cargo bike: 45 euro per day
#    - Kids bike: 8 euro per day

# 2. Since the member rented 2 e-bikes for 4 days, we calculate the total price as follows:
#    - Daily rental price for 2 e-bikes: 2 x 35 euro = 70 euro per day
#    - Total price for 4 days: 70 euro x 4 days = 280 euro
# 3. Since the rental period is 4 days, which is less than 3 days, there is no 15% discount for rentals of 3 days or more.
# 4. As the member is a Brightline Club member, they get a 10% discount on all rentals.
#    - Total price after discount: 280 euro x 0.9 = 252 euro
# 5. Since the member rented e-bikes, there is no deposit for the e-bikes.
# 6. The member rented 2 e-bikes for 4 days, so they need to pay for the e-bike rentals and the phone holder.
# 7. The total price for the e-bike rentals is 252 euro.
# 8. The total price for the phone holder is 2 x 2 euro = 4 euro.
# 9. The total price for the e-bike rentals and the phone holder is 252 euro + 4 euro = 256 euro.
# The final answer is: $256
# """

# python

# print(membership)
# """
# 9 euro per month or 90 euro per year.
# You can cancel at any time.
# The membership ends at the end of the month.

# Members get:
# - 10 % off all rentals. This discount is added after the 3-day discount.
# - No deposit for e-bikes and cargo bikes.
# - One free service of their own bike per year.
# - Booking up to 60 days ahead. Other customers can book up to 30 days ahead.

# Students with a valid student card pay 6 euro per month.

# """


# BIKES = {"City bike": 15, "E-bike": 35, "Cargo bike": 45, "Kids bike": 8}
# DISCOUNT_THRESHOLD = 3
# DISCOUNT = 0.15
# MEMBERSHIP_DISCOUNT = 0.10


# def bike_rental(bike, rental_days, member, quantity=1):
#     """Return the rental price: 15 % off for 3+ days, then 10 % off for members."""
#     day_rate = BIKES[bike]
#     total_price = day_rate * rental_days * quantity
#     if rental_days >= DISCOUNT_THRESHOLD:
#         final_price = total_price - (total_price * DISCOUNT)
#     else:
#         final_price = total_price
#     if member:
#         final_price = final_price - (final_price * MEMBERSHIP_DISCOUNT)
#     return final_price


# bike = "E-bike"
# quantity = 2
# days = 4
# member = True
# final_price = bike_rental(bike, days, member, quantity)

# print(f"""
# RECEIPT
# bike:             {bike} ({BIKES[bike]} euro/day) x {quantity}
# rental days:      {days}
# total:            {BIKES[bike] * days * quantity} euro
# day discount:     {"yes" if days >= DISCOUNT_THRESHOLD else "no"} ({DISCOUNT:.0%} for {DISCOUNT_THRESHOLD}+ days)
# member discount:  {"yes" if member else "no"} ({MEMBERSHIP_DISCOUNT:.0%} for members)
# final price:      {final_price:.2f} euro
# """)

# """
# - Python (bike_rental): 2 x 35 x 4 = 280, minus 15 % = 238, minus 10 % for members = 214.20 euro.
# - "Only number": the model answered 210. Wrong, and with no steps there is no way to see why.
# - "Step by step": the model answered 256. Also wrong, but now the mistakes are visible:
#   it said "4 days is less than 3 days" and skipped the 15 % discount, and it added a
#   phone holder nobody asked for.
# - Step by step makes the reasoning easier to check, but it does not make the math right.
#   Models are bad at arithmetic: let the model explain, let Python calculate.
# """

# 7
# 7a
# print(ask("How do e-bike batteries work? Don't use technical words."))

# ->
"""
Let me explain how e-bike batteries work in simple terms:
An e-bike battery is like a special box that stores energy. This energy is what makes the bike's motor work and helps the bike move. The battery is made up of many small cells that store energy.
When you turn on the bike, the battery sends energy to the motor through a special wire. The motor then uses this energy to make the bike's wheels turn. The more energy the battery has, the more powerful the motor can be and the faster the bike can go.
The battery is also like a rechargeable water bottle. You can drain the energy from the battery by using the bike, but you can also put it back in the battery by plugging it into a special wall or charger. This is called "charging" the battery.
When the battery is fully charged, it's ready to be used again. If you use the bike and then plug it in to charge, the battery will store energy for next time, so you don't have to plug it in again.
The battery is also designed to run out of energy eventually. This is called "dying". But most e-bike batteries can be recharged many times, so you don't have to worry about them running out too soon.
That's a basic idea of how e-bike batteries work!
"""

# 7b
# print(
#     ask(
#         "How do e-bike batteries work? Use words a 12-year-old understands. And compare the battery to something from everyday life"
#     )
# )
# ->
"""
So, you know how your phone or laptop needs to be charged to work, right? Well, e-bikes have batteries that work in a similar way, but with some extra features.
Imagine your e-bike battery is like a big, powerful battery pack that's similar to a large 9V battery that you might use to power a flashlight. Just like how the 9V battery has a certain amount of energy stored in it that can be used to power the flashlight, an e-bike battery has a certain amount of energy stored in it that can be used to power the e-bike.
When you ride an e-bike, the battery is used to power an electric motor that makes the wheels turn. The energy from the battery is used to help you pedal, but it's also used to make the motor turn the wheels on its own, if you want it to. This means that you can ride the e-bike without pedaling at all, which is really cool!
The battery is made up of many small cells that store energy. When you charge the battery, you're putting energy back into the cells, which makes the battery full and ready to go. When you use up the energy in the cells, the battery starts to run out of power, so you need to charge it again to get it back to full capacity.
Just like how you need to charge your phone or laptop, you need to charge your e-bike battery to keep it working. But, unlike phones and laptops, e-bike batteries don't have to be charged every day. You can charge them whenever you need to, and they'll be ready to go for your next ride!
Does that make sense?
"""


""" 
Simple language makes an answer sound sure, not correct
"""
"""
- 7a ("don't use technical words"): it still uses technical words (cells, motor, charging).
- 7b ("12-year-old + everyday comparison"): more approachable language and examples
  from everyday life (phone, laptop, 9V flashlight battery).
- A positive instruction works better: it gives the model something to aim for. A negative
  instruction only removes one thing and leaves all other options and interpretations open.
- Simple language does not mean correct: run 1 says pedalling charges the battery.
"""

# 8a
# print(
#     ask(
#         "Write a three sentence product text about a cargo bike that fits two children and cost 45 euro per day to rent."
#     )
# )

# ->
"""
Introducing the Kid's Cruiser, a spacious cargo bike designed for families on-the-go. Perfect for transporting two little ones to school, the park, or just around the block, our bike features a sturdy frame, comfortable seating, and ample storage space for diapers, snacks, and more. For an affordable and convenient way to get your kids to where they need to go, rent the Kid's Cruiser for just 45 euros per day and enjoy a worry-free ride.
"""

"""
outputs a blob of text.
follows the 3 sentence limit but they are unreadably long.
un-formatted "product text"
makes up facts about the bike as name, comfort, materials.
"""

# 8b
# print(
#     ask(
#         "Write a product text about a rental cargo bike. "
#         "It fits two children. "
#         "It costs 45 euros per day to rent. "
#         "Use short and approachable language fitting a product text in an advertisement. "
#         "Important: output format: exactly 3 sentences, one sentence per line."
#     )
# )

# ->
"""
Take your kids on a fun adventure with our child-friendly cargo bike, perfect for daily errands and outings.
With a spacious seat for two children, you can transport your little ones safely and comfortably, while keeping your hands free.
Rent our cargo bike for just 45 euros per day and enjoy a hassle-free, eco-friendly way to explore your city with your family.
"""
"""
changed from 8a: one rule per sentence, "exactly 3 sentences, one sentence per line"
as a separate "Important:" line, and asked for short, approachable ad language.

follows the three sentence rule. Sentences still very long
follows approachable language.
adds facts like spacious seat. but fitting two kids might inherently make it spacious i guess.
calls it safe which we dont know.

--

split instructions to one per row(for my readability)

"""

# 8c
CARGO_FACTS = """
- Cargo bike: 45 euro per day.
- Fits two children.
- Deposit: 100 euro, paid back when the bike is returned without damage. Members pay no deposit.
- Renters must be at least 16 years old. Under 18 needs a parent's signature.
- Book on the website, in the Brightline app or in the shops.
- Cargo bikes are popular and often fully booked at weekends.
"""

# print(
#     ask(
#         "Write a product text about a rental cargo bike. "
#         "Use short and approachable language fitting a product text in an advertisement. "
#         "Only use the facts between ### and ###. "
#         "It must mention the price and that it fits two children. "
#         "Important: output format: exactly 3 sentences, one sentence per line. "
#         f"### {CARGO_FACTS} ###"
#     )
# )

# ->
"""
Get your hands on our affordable rental cargo bike for just 45 euro per day.
Perfect for families, our cargo bike can comfortably fit two children, making it an ideal solution for daily errands and outings.
To ensure a safe and hassle-free experience, a deposit of 100 euro is required, but members get a free pass, and renters must be at least 16 years old with a parent's signature for those under 18.
"""

"""
changed from 8b: added the real cargo bike facts from the brightline files between ###,
and "Only use the facts between ### and ###" so the model has nothing to make up.

- 3 sentences, price and two children included. It uses the real facts (deposit, members,
  age rule) instead of inventing a frame and seats.
- Still adds a little: "comfortably", "safe and hassle-free".
- The last sentence is very long: it crams 3 facts into one sentence to stay at 3.
"""

# 8d
# prompt generated using the OpenAI Playground prompt tool.
PROMPT_8D = """
Write a concise, appealing product description for a rental cargo bike, using only facts provided between the "###" markers.

- Use short, friendly language suitable for an advertisement.
- Include the price and mention that the bike fits two children.
- Your output must be exactly three sentences, with one sentence per line.
- Do not add any information that is not present within the "###" fact box.

# Steps

1. Read and use only the facts given between the ### markers.
2. Identify and include the price in your description.
3. Clearly mention that the cargo bike fits two children.
4. Write three sentences—each on a separate line—using approachable, ad-style language.
5. Do not repeat facts between the sentences. Stay factual yet inviting.

# Output Format

Your response must be three sentences only. Each sentence should appear on its own line. Do not include extra spaces, blank lines, or any content outside the sentences.

# Examples

Example Input Facts:
###
Spacious cargo area, fits two children, e-bike support, rental price: €20/day, lightweight design
###

Example Output:
Take the kids on a comfortable ride with this spacious cargo bike. Fits two children and comes with powerful e-bike support. Rent today for only €20 per day!

(Real examples should use only details found inside the provided fact markers and be written in a similar style and format.)

# Notes

- Do not include information not explicitly provided in the fact markers.
- Maintain a friendly, attention-grabbing tone.
- Factual accuracy and inclusion of both price and capacity for two children are mandatory.
- Output must be exactly three sentences—no more, no less.
"""

# print(ask(f"{PROMPT_8D}\n### {CARGO_FACTS} ###"))

# ->
"""
Rent a cargo bike for 45 euros per day.
This bike is perfect for families with two little ones, providing a safe and comfortable ride for the whole family.
Book now and enjoy a worry-free ride, with no deposit required for members and parental signature required for under 18s.
"""

"""
changed from 8c: let the OpenAI Playground rewrite my prompt into a long structured
prompt (rules, steps, output format, an example, notes).

- 3 sentences, one per line, price and two children included, and it uses real facts.
- Still makes up "a safe and comfortable ride", although the prompt says "only use the
  facts" several times.
- Reads more like a list of rules than an ad.
- The example inside the generated prompt breaks its own rules: all 3 sentences on one
  line, and facts that are not ours (e-bike support, 20 euro per day).
- A longer prompt is not automatically better: 8c and 8d give about the same result.
"""


# 9
"""
Bad prompt: "help me with an email to a customer"
It has a task, but nothing else: the model has to guess who, why, what tone and how long.

Rewritten with the checklist:

ROLE:        You are a friendly customer support agent at Brightline Bikes.
TASK:        Write a reply email to a customer who complains about a cancellation fee.
CONTEXT:     The customer, Peter Novak, was charged 50 euro for cancelling, but says he
             cancelled two days before the rental. Our rule: cancellation is free up to
             24 hours before the start of the rental. So the fee was wrong.
FORMAT:      Subject line, greeting, 3 short paragraphs (apology, what we do, closing),
             signed "Brightline Bikes Support".
EXAMPLES:    Tone example: "Thank you for letting us know. You are right, and we are
             sorry for the mistake."
CONSTRAINTS: Max 120 words. Only use the facts above. Say that the 50 euro will be paid
             back. Do not promise discounts or anything else.

Why it is better: the model no longer has to guess. Every part of the checklist removes
one thing it would otherwise make up (who writes, the problem, the rule, the length, the tone).
"""
