# ==========================================================
# AI PATTERN PREDICTION V2
# XGBOOST - TIME SERIES
#
# TARGET:
#   predict next kỳ:
#       - XX
#       - FIB
#       - SA3
#       - SNT
#
# DATABASE:
#   katalott
# ==========================================================

# pip install pandas sqlalchemy psycopg2-binary xgboost scikit-learn joblib

# ==========================================================
# IMPORT
# ==========================================================
import math
import joblib
import pandas as pd

from sqlalchemy import create_engine

from xgboost import XGBClassifier

from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from sklearn.metrics import classification_report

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


def is_prime(n):

    if n < 2:
        return False

    for i in range(2, int(math.sqrt(n)) + 1):

        if n % i == 0:
            return False

    return True


# ==========================================================
# BUILD PRIMES
# ==========================================================
PRIMES = set()

for i in range(1000):

    if is_prime(i):
        PRIMES.add(i)


def has_snt(a, b):

    return (
        int(safe3(a)) in PRIMES or
        int(safe3(b)) in PRIMES
    )


# ==========================================================
# LOAD DATA
# ==========================================================
query = """
SELECT *
FROM public.m3dpkqrow
ORDER BY ngay ASC
"""

df = pd.read_sql(query, engine)

print()
print("=" * 60)
print("TOTAL ROW:", len(df))
print("=" * 60)

# ==========================================================
# CLEAN
# ==========================================================
df = df.fillna(0)

# ==========================================================
# BUILD TARGETS
# ==========================================================
df["target_xx"] = df.apply(
    lambda r: int(
        is_xx(r["db1"]) or
        is_xx(r["db2"])
    ),
    axis=1
)

df["target_fib"] = df.apply(
    lambda r: int(
        is_fib(r["db1"]) or
        is_fib(r["db2"])
    ),
    axis=1
)

df["target_sa3"] = df.apply(
    lambda r: int(
        is_sa3(r["db1"]) or
        is_sa3(r["db2"])
    ),
    axis=1
)

df["target_snt"] = df.apply(
    lambda r: int(
        has_snt(r["db1"], r["db2"])
    ),
    axis=1
)

# ==========================================================
# SHIFT TARGET => predict next kỳ
# ==========================================================
df["target_xx_next"] = df["target_xx"].shift(-1)
df["target_fib_next"] = df["target_fib"].shift(-1)
df["target_sa3_next"] = df["target_sa3"].shift(-1)
df["target_snt_next"] = df["target_snt"].shift(-1)

# remove last row
df = df[:-1]

# ==========================================================
# ROLLING FEATURES
# ==========================================================
df["rolling_xx_5"] = (
    df["target_xx"]
    .rolling(5)
    .sum()
    .fillna(0)
)

df["rolling_fib_5"] = (
    df["target_fib"]
    .rolling(5)
    .sum()
    .fillna(0)
)

df["rolling_sa3_5"] = (
    df["target_sa3"]
    .rolling(5)
    .sum()
    .fillna(0)
)

df["rolling_snt_5"] = (
    df["target_snt"]
    .rolling(5)
    .sum()
    .fillna(0)
)

# ==========================================================
# OFF COUNTS
# ==========================================================
df["xoff_count"] = (
    df["xoff"]
    .astype(str)
    .apply(lambda s: 0 if s == "0" else len(s.split(",")))
)

df["yoff_count"] = (
    df["yoff"]
    .astype(str)
    .apply(lambda s: 0 if s == "0" else len(s.split(",")))
)

df["zoff_count"] = (
    df["zoff"]
    .astype(str)
    .apply(lambda s: 0 if s == "0" else len(s.split(",")))
)

# ==========================================================
# FEATURES
# ==========================================================
FEATURES = [

    # ======================================================
    # SUM
    # ======================================================
    "sum_db1",
    "sum_db2",

    # ======================================================
    # X
    # ======================================================
    "x0","x1","x2","x3","x4",
    "x5","x6","x7","x8","x9",

    # ======================================================
    # Y
    # ======================================================
    "y0","y1","y2","y3","y4",
    "y5","y6","y7","y8","y9",

    # ======================================================
    # Z
    # ======================================================
    "z0","z1","z2","z3","z4",
    "z5","z6","z7","z8","z9",

    # ======================================================
    # COUNTS
    # ======================================================
    "snt_count",
    "xx_count",
    "fib_count",
    "sa3_count",
    "g0_count",
    "tdb_count",

    # ======================================================
    # DB DIGITS
    # ======================================================
    "db1x",
    "db1y",
    "db1z",

    "db2x",
    "db2y",
    "db2z",

    # ======================================================
    # OFF COUNTS
    # ======================================================
    "xoff_count",
    "yoff_count",
    "zoff_count",

    # ======================================================
    # ROLLING
    # ======================================================
    "rolling_xx_5",
    "rolling_fib_5",
    "rolling_sa3_5",
    "rolling_snt_5",

    # ======================================================
    # AMOUNT
    # ======================================================
    "db_cnt",
    "gp_cnt",
]

# ==========================================================
# TRAIN FUNCTION
# ==========================================================
def train_model(target_name):

    print()
    print("=" * 60)
    print("TRAIN:", target_name)
    print("=" * 60)

    # ======================================================
    # DATA
    # ======================================================
    X = df[FEATURES]
    y = df[target_name]

    # ======================================================
    # SPLIT
    # ======================================================
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.2,
        shuffle=False
    )

    # ======================================================
    # POSITIVE WEIGHT
    # ======================================================
    pos = y_train.sum()

    neg = len(y_train) - pos

    scale_pos_weight = (
        neg / pos
        if pos > 0
        else 1
    )

    print()
    print("POS:", pos)
    print("NEG:", neg)
    print("WEIGHT:", round(scale_pos_weight, 2))

    # ======================================================
    # MODEL
    # ======================================================
    model = XGBClassifier(

        n_estimators=500,

        max_depth=4,

        learning_rate=0.02,

        subsample=0.8,
        colsample_bytree=0.8,

        scale_pos_weight=scale_pos_weight,

        objective="binary:logistic",

        eval_metric="logloss",

        random_state=42,
    )

    # ======================================================
    # TRAIN
    # ======================================================
    model.fit(X_train, y_train)

    # ======================================================
    # TEST
    # ======================================================
    pred = model.predict(X_test)

    acc = accuracy_score(y_test, pred)

    print()
    print("ACCURACY:", round(acc, 4))

    print()
    print(classification_report(y_test, pred))

    # ======================================================
    # FEATURE IMPORTANCE
    # ======================================================
    importance_df = pd.DataFrame({

        "feature": FEATURES,
        "importance": model.feature_importances_,
    })

    importance_df = importance_df.sort_values(
        by="importance",
        ascending=False
    )

    print()
    print("TOP FEATURES")
    print(
        importance_df.head(15)
    )

    # ======================================================
    # SAVE MODEL
    # ======================================================
    model_name = f"model_{target_name}.pkl"

    joblib.dump(model, model_name)

    print()
    print("SAVE:", model_name)

    # ======================================================
    # PREDICT NEXT
    # ======================================================
    latest = df.iloc[-1]

    latest_df = pd.DataFrame([latest[FEATURES]])

    proba = model.predict_proba(latest_df)[0][1]

    print()
    print("NEXT KỲ PROBABILITY")
    print(
        f"{target_name} => "
        f"{round(proba * 100, 2)}%"
    )

    return model, proba


# ==========================================================
# TRAIN ALL
# ==========================================================
results = {}

targets = [

    "target_xx_next",
    "target_fib_next",
    "target_sa3_next",
    "target_snt_next",
]

for target in targets:

    model, proba = train_model(target)

    results[target] = proba

# ==========================================================
# FINAL RESULT
# ==========================================================
print()
print("=" * 60)
print("FINAL PREDICT NEXT KỲ")
print("=" * 60)

for k, v in results.items():

    print(
        f"{k} => "
        f"{round(v * 100, 2)}%"
    )

# ==========================================================
# AI NUMBER GENERATOR
# ==========================================================
print()
print("=" * 60)
print("AI GỢI Ý")
print("=" * 60)

# ==========================================================
# XX
# ==========================================================
if results["target_xx_next"] > 0.5:

    print()
    print("Ưu tiên XX")

    xx_numbers = [

        "001","002","003",

        "111","112","113",

        "221","223","232",

        "334","343","443",

        "556","565","655",

        "778","787","877",

        "889","898","988",
    ]

    print(xx_numbers[:10])

# ==========================================================
# FIB
# ==========================================================
if results["target_fib_next"] > 0.5:

    print()
    print("Ưu tiên FIB")

    fib_numbers = [

        "011","101","110",

        "112","121","211",

        "123","132","213",
        "231","312","321",

        "235","253","325",
        "352","523","532",

        "347","374","437",
        "473","734","743",
    ]

    print(fib_numbers[:10])

# ==========================================================
# SA3
# ==========================================================
if results["target_sa3_next"] > 0.5:

    print()
    print("Ưu tiên SA3")

    sa3_numbers = [

        "012","021","102",
        "120","201","210",

        "123","132","213",
        "231","312","321",

        "234","243","324",
        "342","423","432",

        "345","354","435",
        "453","534","543",
    ]

    print(sa3_numbers[:10])

# ==========================================================
# SNT
# ==========================================================
if results["target_snt_next"] > 0.5:

    print()
    print("Ưu tiên SNT")

    prime_numbers = [

        "113","127","131",
        "137","139","149",

        "151","157","163",
        "167","173","179",

        "181","191","193",
        "197","199","211",
    ]

    print(prime_numbers[:10])

print()
print("=" * 60)
print("DONE")
print("=" * 60)