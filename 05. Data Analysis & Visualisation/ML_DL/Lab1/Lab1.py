from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import sklearn


DATA = Path(__file__).parent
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
print("------------------------")
print(f"head: \n{df.head()}")
print("------------------------")
print(f"shape: \n{df.shape}")
print("------------------------")