from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

DATA = Path(__file__).parent / "data"
apartments = pd.read_csv(DATA / "apartments.csv")
churn = pd.read_csv(DATA / "churn.csv")

print("\033[H\033[2J\033[3J", end="")  # clear terminal on run

# 1
print("1.")
print("------------------------")
y = apartments["price_kr"]
X = apartments.drop(columns="price_kr")
X = pd.get_dummies(X, columns=["district"], dtype=int)
print(X.columns)
print("------------------------")
# 2
print("2.")
print("------------------------")
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)
print(f" train rows: {len(X_train)}")
print(f" test rows: {len(X_test)}")
# 3
print("3.")
print("------------------------")
model = LinearRegression()
model.fit(X_train, y_train)
print(f"R²: {model.score(X_test, y_test)}")
print("------------------------")
# 4
print("4.")
print("------------------------")
print(pd.Series(model.coef_, index=X.columns))
print("""
Balcony adds ~146300 kr
Extra km from centre - ~108900kr""")
print("------------------------")
# 5
print("5.")
print("------------------------")
new_apt = pd.DataFrame(
    {
        "area_m2": [65],
        "rooms": [3],
        "floor": [2],
        "year_built": [1995],
        "distance_center_km": [1.8],
        "balcony": [1],
        "monthly_fee_kr": [3500],
        "district_Luthagen": [1],
    }
).reindex(columns=X.columns, fill_value=0)

price = model.predict(new_apt)
print(f"Predicted price: {price[0]:,.0f} kr")
print("------------------------")
# 6
print("6.")
print("------------------------")
print(churn["churned"].value_counts())
print("------------------------")
# 7
print("7.")
print("------------------------")
X = churn.drop(columns=["customer_id", "churned"])
y = churn["churned"]
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)
model = LogisticRegression(max_iter=1000)
model.fit(X_train, y_train)
print(f"accuracy score: {model.score(X_test, y_test)}")
print("------------------------")
# 8
print("8.")
print("------------------------")
pred = model.predict(X_test)
prob = model.predict_proba(X_test)
print(pred[:5])
print(prob[:5])
# Each row in prob is [chance of staying (0), chance of churning (1)].
# The two numbers always add up to 1 (100%).
# The prediction in pred is the class with the higher chance:
# if churn > 0.5 the model predicts 1 (churns), otherwise 0 (stays).
print("------------------------")
# 9
print("9.")
print("------------------------")
tree = DecisionTreeClassifier(max_depth=3, random_state=42)
tree.fit(X_train, y_train)
print(f"Tree accuracy: {tree.score(X_test, y_test):.3f}")
# 10
print("10.")
print("------------------------")
print(export_text(tree, feature_names=list(X_test.columns)))
# The tree first asks for days_since_last_order. no.
print("------------------------")
# 11
print("11.")
print("------------------------")
features = churn[["orders_last_year", "avg_order_value"]]
scaled = StandardScaler().fit_transform(features)

kmeans = KMeans(n_clusters=3, n_init=10, random_state=42)
churn["group"] = kmeans.fit_predict(scaled)

print(churn["group"].value_counts())
print(churn.drop(columns="customer_id").groupby("group").mean().round(2))
print("------------------------")
