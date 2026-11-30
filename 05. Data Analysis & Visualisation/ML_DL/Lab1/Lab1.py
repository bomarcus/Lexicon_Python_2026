from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import sklearn

DATA = Path(__file__).parent
df = pd.read_csv(DATA / "apartments.csv")


# 1
print(sklearn.__version__)
print(pd.__version__)

# 2
print(df.apartments.head())