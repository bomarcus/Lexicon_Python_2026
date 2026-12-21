from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import sklearn
from sklearn.linear_model import LinearRegression


DATA = Path(__file__).parent / "data"
df = pd.read_csv(DATA / "apartments.csv")


print("\033[H\033[2J\033[3J", end="")  # clear terminal on run
# 1
print("1.")
print("------------------------")
print(f"sklearn version: {sklearn.__version__}")
print(f"pandas version: {pd.__version__}")
print("------------------------")
# 2
print("2.")
print(f"head: \n{df.head()}")
print("------------------------")
print(f"shape: \n{df.shape}")
print("------------------------")
# 3
print("3.")
stats = df["price_kr"].describe()
print(f"describe:\nmin: {stats['min']}\nmax: {stats['max']}\nmean: {stats['mean']}")
print("------------------------")

# 4
print("4.")
print(df.groupby("district")["price_kr"].mean().sort_values(ascending=False))

# 5
"""
y - price_kr
x - area_m2, district and distance_center_km are points of interest for potential buyers

we are looking for an answer that is a real value number so this is regression.
regression models predict continiuos values
"""

# 6
"""
a) Guess tomorrow's temperature
    - Supervised. Regression - the answer is a real number.
b) Sort emails into spam / not spam. Classification.
    - Supervised. Classification
c) Find groups of similar customers, without any labels
    - Unsupervised.
d) Guess how many minutes a delivery will take
    - Supervised. Real number - regression.
e) Decide if a photo shows a cat or a dog
    - Supervised - Classification.
f) Find unusual bank transactions without knowing which ones are fraud
    - Unsupervised.
"""
# 7
plt.scatter(df["area_m2"], df["price_kr"])
plt.title("title")
plt.xlabel("area_m2")
plt.ylabel("price_kr")
# plt.show()
print("------------------------")
"""Greater square meter of apartments is more expensive."""

# 8
print("8.")
model = LinearRegression()
model.fit(df[["area_m2"]], df["price_kr"])
print("model coefficient: ", model.coef_)
print("model intercept: ", model.intercept_)
print("------------------------")
# 9
print("9.")
apt = pd.DataFrame({"area_m2": [70]})
price = model.predict(apt)
print(price)
# coef_ ≈ 38 172: every extra m² adds about 38 000 kr to the predicted price.
# intercept_ ≈ 494 000: the model's base price at 0 m² (just a starting point, not a real apartment).
print("------------------------")

print("10.")
apts = pd.DataFrame({"area_m2": [30, 70, 120]})
price = model.predict(apts)
print(price)

print((price[1] - price[0]) / (70 - 30))
print((price[2] - price[1]) / (120 - 70))

print("------------------------")