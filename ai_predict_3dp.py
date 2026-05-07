# ==========================================================
# AI 3D PREDICT - XGBOOST VERSION
# DATABASE: katalott
# TARGET:
#   predict TOP numbers for next kỳ
# ==========================================================

# pip install pandas sqlalchemy psycopg2-binary xgboost scikit-learn

# ==========================================================
# IMPORT
# ==========================================================
import pandas as pd
import numpy as np

from sqlalchemy import create_engine

from xgboost import XGBClassifier

from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

# ==========================================================
# CONFIG DB
# ==========================================================
DB_HOST = "localhost"
DB_PORT = "5432"
DB_NAME = "katalott"
DB_USER = "postgres"
DB_PASS = "bin"

DATABASE_URL = (
    f"postgresql+psycopg2://{DB_USER}:{DB_PASS}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

engine = create_engine(DATABASE_URL)

# ==========================================================
# HELPERS
# ==========================================================
def safe3(v):

    if v is None:
        return "000"

    return str(v).strip().zfill(3)


def digits(v):

    v = safe3(v)

    return (
        int(v[0]),
        int(v[1]),
        int(v[2]),
    )


def sum_digits(v):

    x, y, z = digits(v)

    return x + y + z


def is_xx(v):

    x, y, z = digits(v)

    return (
        x == y or
        y == z or
        x == z
    )


def is_fib(v):

    x, y, z = digits(v)

    return (
        x + y == z or
        x + z == y or
        y + z == x
    )


def is_sa3(v):

    d = sorted(list(digits(v)))

    return (
        d[1] == d[0] + 1 and
        d[2] == d[1] + 1
    )


def odd_even(v):

    v = int(v)

    return 0 if v % 2 == 0 else 1


# ==========================================================
# LOAD DATA
# ==========================================================
query = """
SELECT *
FROM public.m3dpkqrow
ORDER BY ngay ASC
"""

df = pd.read_sql(query, engine)

print("TOTAL ROW:", len(df))

# ==========================================================
# BUILD TRAINING DATASET
# ==========================================================
rows = []

all_numbers = [str(i).zfill(3) for i in range(1000)]

# ----------------------------------------------------------
# build history cache
# ----------------------------------------------------------
history = []

for idx, row in df.iterrows():

    current = []

    # ======================================================
    # N20
    # ======================================================
    nums = [

        row["db1"],
        row["db2"],

        row["g11"],
        row["g12"],
        row["g13"],
        row["g14"],

        row["g21"],
        row["g22"],
        row["g23"],
        row["g24"],
        row["g25"],
        row["g26"],

        row["g31"],
        row["g32"],
        row["g33"],
        row["g34"],
        row["g35"],
        row["g36"],
        row["g37"],
        row["g38"],
    ]

    nums = [safe3(x) for x in nums if x is not None]

    current_set = set(nums)

    # ======================================================
    # HISTORY
    # ======================================================
    prev_5 = history[-5:] if len(history) >= 5 else history
    prev_10 = history[-10:] if len(history) >= 10 else history
    prev_30 = history[-30:] if len(history) >= 30 else history

    prev5_flat = [x for sub in prev_5 for x in sub]
    prev10_flat = [x for sub in prev_10 for x in sub]
    prev30_flat = [x for sub in prev_30 for x in sub]

    # ======================================================
    # CREATE TRAIN ROWS
    # ======================================================
    for num in all_numbers:

        x, y, z = digits(num)

        target = 1 if num in current_set else 0

        row_data = {

            # ==============================================
            # DIGITS
            # ==============================================
            "x": x,
            "y": y,
            "z": z,

            # ==============================================
            # BASIC
            # ==============================================
            "sum": sum_digits(num),

            "odd_even": odd_even(num),

            "xx": int(is_xx(num)),
            "fib": int(is_fib(num)),
            "sa3": int(is_sa3(num)),

            # ==============================================
            # HISTORY
            # ==============================================
            "freq_5": prev5_flat.count(num),
            "freq_10": prev10_flat.count(num),
            "freq_30": prev30_flat.count(num),

            "hit_prev": int(num in prev5_flat),

            # ==============================================
            # TARGET
            # ==============================================
            "target": target,
        }

        rows.append(row_data)

    history.append(nums)

    print(f"BUILD {idx+1}/{len(df)}")

# ==========================================================
# DATAFRAME
# ==========================================================
train_df = pd.DataFrame(rows)

print(train_df.head())

# ==========================================================
# FEATURES
# ==========================================================
FEATURES = [

    "x",
    "y",
    "z",

    "sum",

    "odd_even",

    "xx",
    "fib",
    "sa3",

    "freq_5",
    "freq_10",
    "freq_30",

    "hit_prev",
]

TARGET = "target"

X = train_df[FEATURES]
y = train_df[TARGET]

# ==========================================================
# SPLIT
# ==========================================================
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    shuffle=False
)

# ==========================================================
# MODEL
# ==========================================================
model = XGBClassifier(

    n_estimators=300,
    max_depth=6,
    learning_rate=0.05,

    subsample=0.8,
    colsample_bytree=0.8,

    objective="binary:logistic",

    eval_metric="logloss",

    random_state=42,
)

# ==========================================================
# TRAIN
# ==========================================================
print("TRAINING...")

model.fit(X_train, y_train)

print("TRAIN DONE")

# ==========================================================
# EVALUATE
# ==========================================================
pred = model.predict(X_test)

acc = accuracy_score(y_test, pred)

print("ACCURACY:", acc)

# ==========================================================
# PREDICT NEXT KỲ
# ==========================================================
print()
print("PREDICT NEXT KỲ")
print("=" * 50)

# ----------------------------------------------------------
# latest history
# ----------------------------------------------------------
latest_5 = history[-5:]
latest_10 = history[-10:]
latest_30 = history[-30:]

flat5 = [x for sub in latest_5 for x in sub]
flat10 = [x for sub in latest_10 for x in sub]
flat30 = [x for sub in latest_30 for x in sub]

predict_rows = []

for num in all_numbers:

    x, y, z = digits(num)

    row_data = {

        "x": x,
        "y": y,
        "z": z,

        "sum": sum_digits(num),

        "odd_even": odd_even(num),

        "xx": int(is_xx(num)),
        "fib": int(is_fib(num)),
        "sa3": int(is_sa3(num)),

        "freq_5": flat5.count(num),
        "freq_10": flat10.count(num),
        "freq_30": flat30.count(num),

        "hit_prev": int(num in flat5),
    }

    predict_rows.append(row_data)

predict_df = pd.DataFrame(predict_rows)

# ==========================================================
# PROBABILITY
# ==========================================================
proba = model.predict_proba(predict_df)[:, 1]

predict_df["number"] = all_numbers
predict_df["prob"] = proba

predict_df = predict_df.sort_values(
    by="prob",
    ascending=False
)

# ==========================================================
# TOP 20
# ==========================================================
print()
print("TOP 20")
print("=" * 50)

top20 = predict_df.head(20)

print(top20[["number", "prob"]])

# ==========================================================
# TOP 5
# ==========================================================
print()
print("TOP 5 GỢI Ý")
print("=" * 50)

top5 = top20.head(5)

for i, row in top5.iterrows():

    print(
        f"{row['number']} "
        f"=> {round(row['prob'] * 100, 2)}%"
    )