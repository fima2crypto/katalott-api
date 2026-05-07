# ==========================================================
# IMPORT
# ==========================================================
from sqlalchemy import create_engine, text
import pandas as pd
import math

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
def parse_group(s):

    if s is None:
        return []

    s = str(s).strip()

    if s == "":
        return []

    return [x.strip() for x in s.split() if x.strip()]


def digits(s):

    s = str(s).strip().zfill(3)

    return [
        int(s[0]),
        int(s[1]),
        int(s[2]),
    ]


def sum_digits(s):
    return sum(digits(s))


def odd_even(s):
    return "C" if int(str(s).strip()) % 2 == 0 else "L"


def is_xx(s):

    x, y, z = digits(s)

    return (
        x == y or
        y == z or
        x == z
    )


def is_sa3(s):

    d = sorted(digits(s))

    return (
        d[1] == d[0] + 1 and
        d[2] == d[1] + 1
    )


def is_fib(s):

    x, y, z = digits(s)

    return (
        x + y == z or
        x + z == y or
        y + z == x
    )


def count_tdb(a, b):

    a = str(a).strip()
    b = str(b).strip()

    sa = set(a)

    cnt = 0

    for c in b:
        if c in sa:
            cnt += 1

    return cnt


# ==========================================================
# PRIME
# ==========================================================
def is_prime(n):

    if n < 2:
        return False

    for i in range(2, int(math.sqrt(n)) + 1):

        if n % i == 0:
            return False

    return True


PRIMES = set()

for i in range(1000):

    if is_prime(i):
        PRIMES.add(i)


# ==========================================================
# READ DATA
# ==========================================================
query = """
SELECT *
FROM public.m3dpkq
ORDER BY ngay DESC
"""

df = pd.read_sql(query, engine)

print("TOTAL:", len(df))

# ==========================================================
# BUILD FUTURE MAP
# ==========================================================
future_set = set()
future_map = {}

for i in reversed(range(len(df))):

    row = df.iloc[i]

    arr = (
        parse_group(row["db"]) +
        parse_group(row["g1"]) +
        parse_group(row["g2"]) +
        parse_group(row["g3"])
    )

    future_map[i] = set(future_set)

    for x in arr:
        future_set.add(x)

# ==========================================================
# UPSERT SQL
# ==========================================================
sql = text("""
INSERT INTO public.m3dpkqrow
(
    ky,
    thu,
    ngay,

    db,
    g1,
    g2,
    g3,

    db1,
    db2,

    g11,
    g12,
    g13,
    g14,

    g21,
    g22,
    g23,
    g24,
    g25,
    g26,

    g31,
    g32,
    g33,
    g34,
    g35,
    g36,
    g37,
    g38,

    n20,

    sum_db1,
    sum_db2,
    sum_txt,

    dbx,
    dby,
    dbz,

    dd,

    x0,x1,x2,x3,x4,x5,x6,x7,x8,x9,
    xoff,

    y0,y1,y2,y3,y4,y5,y6,y7,y8,y9,
    yoff,

    z0,z1,z2,z3,z4,z5,z6,z7,z8,z9,
    zoff,

    snt,
    snt_count,

    xx,
    xx_count,

    tdb,
    tdb_count,

    sa3,
    sa3_count,

    fib,
    fib_count,

    g0,
    g0_count,

    db_cnt,
    db_amt,

    gp_cnt,
    gp_amt,

    g1_cnt,
    g1_amt,

    g2_cnt,
    g2_amt,

    g3_cnt,
    g3_amt,

    updated_at
)
VALUES
(
    :ky,
    :thu,
    :ngay,

    :db,
    :g1,
    :g2,
    :g3,

    :db1,
    :db2,

    :g11,
    :g12,
    :g13,
    :g14,

    :g21,
    :g22,
    :g23,
    :g24,
    :g25,
    :g26,

    :g31,
    :g32,
    :g33,
    :g34,
    :g35,
    :g36,
    :g37,
    :g38,

    :n20,

    :sum_db1,
    :sum_db2,
    :sum_txt,

    :dbx,
    :dby,
    :dbz,

    :dd,

    :x0,:x1,:x2,:x3,:x4,:x5,:x6,:x7,:x8,:x9,
    :xoff,

    :y0,:y1,:y2,:y3,:y4,:y5,:y6,:y7,:y8,:y9,
    :yoff,

    :z0,:z1,:z2,:z3,:z4,:z5,:z6,:z7,:z8,:z9,
    :zoff,

    :snt,
    :snt_count,

    :xx,
    :xx_count,

    :tdb,
    :tdb_count,

    :sa3,
    :sa3_count,

    :fib,
    :fib_count,

    :g0,
    :g0_count,

    :db_cnt,
    :db_amt,

    :gp_cnt,
    :gp_amt,

    :g1_cnt,
    :g1_amt,

    :g2_cnt,
    :g2_amt,

    :g3_cnt,
    :g3_amt,

    now()
)

ON CONFLICT (ky)
DO UPDATE SET
updated_at = now()
""")

# ==========================================================
# PROCESS
# ==========================================================
with engine.begin() as conn:

    for i, row in df.iterrows():

        db = parse_group(row["db"])
        g1 = parse_group(row["g1"])
        g2 = parse_group(row["g2"])
        g3 = parse_group(row["g3"])

        n20 = db + g1 + g2 + g3

        db1 = db[0] if len(db) > 0 else None
        db2 = db[1] if len(db) > 1 else None

        db1x, db1y, db1z = digits(db1 or "000")
        db2x, db2y, db2z = digits(db2 or "000")

        x = [0] * 10
        y = [0] * 10
        z = [0] * 10

        for s in n20:

            dx, dy, dz = digits(s)

            x[dx] += 1
            y[dy] += 1
            z[dz] += 1

        xoff = ",".join([str(i) for i in range(10) if x[i] == 0])
        yoff = ",".join([str(i) for i in range(10) if y[i] == 0])
        zoff = ",".join([str(i) for i in range(10) if z[i] == 0])

        snt = [s for s in n20 if int(s) in PRIMES]
        xx = [s for s in n20 if is_xx(s)]
        sa3 = [s for s in n20 if is_sa3(s)]
        fib = [s for s in n20 if is_fib(s)]

        future_values = future_map[i]

        g0 = [s for s in n20 if s in future_values]

        data = {

            "ky": str(row["ky"]).strip(),
            "thu": str(row["thu"]).strip(),
            "ngay": row["ngay"],

            "db": str(row["db"]).strip(),
            "g1": str(row["g1"]).strip(),
            "g2": str(row["g2"]).strip(),
            "g3": str(row["g3"]).strip(),

            "db1": db1,
            "db2": db2,

            "g11": g1[0] if len(g1) > 0 else None,
            "g12": g1[1] if len(g1) > 1 else None,
            "g13": g1[2] if len(g1) > 2 else None,
            "g14": g1[3] if len(g1) > 3 else None,

            "g21": g2[0] if len(g2) > 0 else None,
            "g22": g2[1] if len(g2) > 1 else None,
            "g23": g2[2] if len(g2) > 2 else None,
            "g24": g2[3] if len(g2) > 3 else None,
            "g25": g2[4] if len(g2) > 4 else None,
            "g26": g2[5] if len(g2) > 5 else None,

            "g31": g3[0] if len(g3) > 0 else None,
            "g32": g3[1] if len(g3) > 1 else None,
            "g33": g3[2] if len(g3) > 2 else None,
            "g34": g3[3] if len(g3) > 3 else None,
            "g35": g3[4] if len(g3) > 4 else None,
            "g36": g3[5] if len(g3) > 5 else None,
            "g37": g3[6] if len(g3) > 6 else None,
            "g38": g3[7] if len(g3) > 7 else None,

            "n20": "-".join(n20),

            "sum_db1": sum_digits(db1 or "000"),
            "sum_db2": sum_digits(db2 or "000"),
            "sum_txt": f"{sum_digits(db1 or '000')}-{sum_digits(db2 or '000')}",

            "dbx": f"{db1x}-{db2x}",
            "dby": f"{db1y}-{db2y}",
            "dbz": f"{db1z}-{db2z}",

            "dd": odd_even(db1 or "0") + odd_even(db2 or "0"),

            "x0": x[0],
            "x1": x[1],
            "x2": x[2],
            "x3": x[3],
            "x4": x[4],
            "x5": x[5],
            "x6": x[6],
            "x7": x[7],
            "x8": x[8],
            "x9": x[9],

            "xoff": xoff,

            "y0": y[0],
            "y1": y[1],
            "y2": y[2],
            "y3": y[3],
            "y4": y[4],
            "y5": y[5],
            "y6": y[6],
            "y7": y[7],
            "y8": y[8],
            "y9": y[9],

            "yoff": yoff,

            "z0": z[0],
            "z1": z[1],
            "z2": z[2],
            "z3": z[3],
            "z4": z[4],
            "z5": z[5],
            "z6": z[6],
            "z7": z[7],
            "z8": z[8],
            "z9": z[9],

            "zoff": zoff,

            "snt": "-".join(snt),
            "snt_count": len(snt),

            "xx": "-".join(xx),
            "xx_count": len(xx),

            "tdb": f"{db1}-{db2}",
            "tdb_count": count_tdb(db1 or "", db2 or ""),

            "sa3": "-".join(sa3),
            "sa3_count": len(sa3),

            "fib": "-".join(fib),
            "fib_count": len(fib),

            "g0": "-".join(g0),
            "g0_count": len(g0),

            "db_cnt": row["db_cnt"] or 0,
            "db_amt": row["db_amt"] or 0,

            "gp_cnt": row["gp_cnt"] or 0,
            "gp_amt": row["gp_amt"] or 0,

            "g1_cnt": row["g1_cnt"] or 0,
            "g1_amt": row["g1_amt"] or 0,

            "g2_cnt": row["g2_cnt"] or 0,
            "g2_amt": row["g2_amt"] or 0,

            "g3_cnt": row["g3_cnt"] or 0,
            "g3_amt": row["g3_amt"] or 0,
        }

        conn.execute(sql, data)

        if i % 100 == 0:
            print(f"UPSERT {i}/{len(df)}")

print("DONE")