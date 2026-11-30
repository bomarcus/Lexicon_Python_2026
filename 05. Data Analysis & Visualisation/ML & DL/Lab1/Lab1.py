from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

DATA = Path(__file__).parent
df = pd.read_csv(DATA / "apartments.csv")
