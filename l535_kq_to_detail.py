"""
update_l535kqdetail.py
──────────────────────
Doc du lieu tu public.l535kq, tinh toan toan bo chi so,
upsert vao public.l535kqdetail.

Usage:
    python update_l535kqdetail.py [--n_ky 50] [--qh_ky 20]

    --n_ky   : so ky moi nhat can update (mac dinh: 0 = tat ca)
    --qh_ky  : tham so QH ky de tinh QHL (mac dinh: 20)
"""

import argparse
import os
import psycopg2
import psycopg2.extras
from datetime import datetime, timezone

# ── constants ─────────────────────────────────────────────────────────────────

PRIMES   = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31}
ALL_NUMS = list(range(1, 36))

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://postgres:bin@localhost:5432/katalott"
)

# ── parse helpers ─────────────────────────────────────────────────────────────

def parse_num(v) -> int:
    """Convert bpchar / str / int / None tu DB sang int an toan."""
    if v is None:          return 0
    if isinstance(v, int): return v
    s = str(v).strip()
    return int(s) if s else 0

def is_even(n: int) -> bool:
    return n % 2 == 0

def get_n15(row) -> list:
    """Luon tra ve list[int] du DB luu bpchar hay int."""
    return [
        parse_num(row["n1"]), parse_num(row["n2"]), parse_num(row["n3"]),
        parse_num(row["n4"]), parse_num(row["n5"]),
    ]

def get_n6(row) -> int:
    return parse_num(row["n6"])

def get_int(row, col) -> int:
    return int(row[col] or 0)

# ── compute helpers ───────────────────────────────────────────────────────────

def compute_ke(nums: list) -> int:
    s = sorted(nums)
    return sum(1 for i in range(len(s) - 1) if s[i+1] - s[i] == 1)

def compute_mod(nums: list) -> str:
    unit_map = {}
    for n in nums:
        unit_map.setdefault(n % 10, []).append(n)
    parts = [
        f"{u}{len(g)}"
        for u, g in sorted(unit_map.items())
        if len(g) >= 2
    ]
    return ",".join(parts)

def compute_level(n15: list) -> str:
    return "".join(
        str(sum(1 for n in n15 if n // 10 == d))
        for d in range(4)
    )

def compute_cl5(n15: list) -> str:
    return "".join("C" if is_even(n) else "L" for n in n15)

def compute_dbx(n6: int) -> str:
    if 1 <= n6 <= 4: return "X"
    if 5 <= n6 <= 8: return "Y"
    return "Z"

def compute_pattern_cnt(val: str, cache: list, idx: int):
    for j in range(idx + 1, len(cache)):
        if cache[j] == val:
            return j - idx
    return None

def compute_jpp(n15: list, all_rows: list, idx: int):
    target = set(n15)
    union  = set()
    for j in range(idx + 1, len(all_rows)):
        for n in get_n15(all_rows[j]):
            union.add(n)
        if target.issubset(union):
            return j - idx
    return None

def compute_qhl(all_rows: list, idx: int, qh_ky: int) -> list:
    seen = set()
    end  = min(idx + qh_ky, len(all_rows) - 1)
    for j in range(idx + 1, end + 1):
        for n in get_n15(all_rows[j]):
            seen.add(n)
    return [n for n in ALL_NUMS if n not in seen]

def compute_jpck(all_rows: list, idx: int) -> int:
    for j in range(idx, len(all_rows)):
        if get_int(all_rows[j], "dd_cnt") > 0:
            return j - idx
    return len(all_rows) - idx

def compute_jpmatch(n15: list, all_rows: list, idx: int):
    target   = set(n15)
    best_cnt = 0
    best_j   = -1
    for j in range(idx + 1, len(all_rows)):
        cnt = sum(1 for n in get_n15(all_rows[j]) if n in target)
        if cnt > best_cnt:
            best_cnt = cnt
            best_j   = j
    if best_j == -1:
        return None, 0
    r    = all_rows[best_j]
    ky   = (r["ky"] or "").strip()
    nums = get_n15(r)
    lech = best_j - idx
    return f"{lech} ({ky}: {'-'.join(map(str, nums))})", best_cnt

def compute_stats(n15: list, n6: int, prev_n15: list) -> dict:
    dec0 = sum(1 for n in n15 if n // 10 == 0)
    dec1 = sum(1 for n in n15 if n // 10 == 1)
    dec2 = sum(1 for n in n15 if n // 10 == 2)
    dec3 = sum(1 for n in n15 if n // 10 == 3)

    dd   = ("C" if is_even(n15[0]) else "L") + ("C" if is_even(n15[4]) else "L")
    dbx  = compute_dbx(n6)
    dbdd = "C" if is_even(n6) else "L"
    sc   = sum(1 for n in n15 if is_even(n))

    present_decs = {n // 10 for n in n15}
    cam = ",".join(str(d) for d in range(4) if d not in present_decs)

    snt     = [n for n in n15 if n in PRIMES]
    snt_cnt = len(snt)

    unit_map = {}
    for n in n15:
        unit_map.setdefault(n % 10, []).append(n)
    xx = sorted(n for g in unit_map.values() if len(g) >= 2 for n in g)

    ke  = compute_ke(n15)
    mod = compute_mod(n15)
    sm  = sum(n15)

    n15_set = set(n15)
    t1 = sum(1 for p in prev_n15 if (p - 1) in n15_set)
    g0 = sum(1 for p in prev_n15 if p       in n15_set)
    p1 = sum(1 for p in prev_n15 if (p + 1) in n15_set)

    return dict(
        dec0=dec0, dec1=dec1, dec2=dec2, dec3=dec3,
        dd=dd, dbx=dbx, dbdd=dbdd, sc=sc,
        cam=cam or None,
        snt="-".join(map(str, snt)) if snt else None,
        snt_cnt=snt_cnt,
        xx="-".join(map(str, xx)) if xx else None,
        ke=ke,
        mod=mod or None,
        sum=sm,
        t1=t1, g0=g0, p1=p1,
    )

# ── build detail row ──────────────────────────────────────────────────────────

def build_detail_row(row, prev_n15, all_rows, idx, qh_ky,
                     level_cache, cl5_cache) -> dict:
    n15 = get_n15(row)
    n6  = get_n6(row)

    stats     = compute_stats(n15, n6, prev_n15)
    level     = compute_level(n15)
    cl5       = compute_cl5(n15)
    level_cnt = compute_pattern_cnt(level, level_cache, idx)
    cl5_cnt   = compute_pattern_cnt(cl5,   cl5_cache,   idx)
    jpp       = compute_jpp(n15, all_rows, idx)
    qhl       = compute_qhl(all_rows, idx, qh_ky)
    qh_set    = set(qhl)
    qh_hit    = sorted(n for n in n15 if n in qh_set)
    qhc       = len(qhl)
    jpck      = compute_jpck(all_rows, idx)
    jpm_info, jpm_cnt = compute_jpmatch(n15, all_rows, idx)

    is_no  = get_int(row, "dd_cnt") > 0
    is_chi = get_int(row, "g1_amt") > 10_000_000 or get_int(row, "g2_amt") > 5_000_000

    return dict(
        ky      = (row["ky"] or "").strip(),
        qh_ky   = qh_ky,
        thu     = (row["thu"] or "").strip() or None,
        ngay    = row["ngay"],
        dot     = (row["dot"] or "").strip() or None,
        n1=n15[0], n2=n15[1], n3=n15[2], n4=n15[3], n5=n15[4], n6=n6,
        dd_cnt=get_int(row,"dd_cnt"), dd_amt=get_int(row,"dd_amt"),
        g1_cnt=get_int(row,"g1_cnt"), g1_amt=get_int(row,"g1_amt"),
        g2_cnt=get_int(row,"g2_cnt"), g2_amt=get_int(row,"g2_amt"),
        g3_cnt=get_int(row,"g3_cnt"), g3_amt=get_int(row,"g3_amt"),
        g4_cnt=get_int(row,"g4_cnt"), g4_amt=get_int(row,"g4_amt"),
        g5_cnt=get_int(row,"g5_cnt"), g5_amt=get_int(row,"g5_amt"),
        kk_cnt=get_int(row,"kk_cnt"), kk_amt=get_int(row,"kk_amt"),
        **stats,
        level=level,   level_cnt=level_cnt,
        cl5=cl5,       cl5_cnt=cl5_cnt,
        jpp=jpp,
        qh_hit=",".join(map(str, qh_hit)) if qh_hit else None,
        qhl   =",".join(map(str, qhl))    if qhl    else None,
        qhc   =qhc,
        jpck  =jpck,
        jpm_info=jpm_info,
        jpm_cnt =jpm_cnt,
        is_no =is_no,
        is_chi=is_chi,
        updated_at=datetime.now(timezone.utc),
    )

# ── upsert SQL ────────────────────────────────────────────────────────────────

UPSERT_SQL = """
INSERT INTO public.l535kqdetail (
    ky, qh_ky,
    thu, ngay, dot,
    n1, n2, n3, n4, n5, n6,
    dd_cnt, dd_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt, g3_cnt, g3_amt,
    g4_cnt, g4_amt, g5_cnt, g5_amt, kk_cnt, kk_amt,
    dec0, dec1, dec2, dec3,
    dbx, dbdd, dd, sc, cam,
    snt, snt_cnt, xx, ke,
    t1, g0, p1, mod, sum,
    level, level_cnt, cl5, cl5_cnt,
    jpp,
    qh_hit, qhl, qhc,
    jpck,
    jpm_info, jpm_cnt,
    is_no, is_chi, updated_at
) VALUES (
    %(ky)s, %(qh_ky)s,
    %(thu)s, %(ngay)s, %(dot)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s,
    %(dd_cnt)s, %(dd_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s, %(g3_cnt)s, %(g3_amt)s,
    %(g4_cnt)s, %(g4_amt)s, %(g5_cnt)s, %(g5_amt)s, %(kk_cnt)s, %(kk_amt)s,
    %(dec0)s, %(dec1)s, %(dec2)s, %(dec3)s,
    %(dbx)s, %(dbdd)s, %(dd)s, %(sc)s, %(cam)s,
    %(snt)s, %(snt_cnt)s, %(xx)s, %(ke)s,
    %(t1)s, %(g0)s, %(p1)s, %(mod)s, %(sum)s,
    %(level)s, %(level_cnt)s, %(cl5)s, %(cl5_cnt)s,
    %(jpp)s,
    %(qh_hit)s, %(qhl)s, %(qhc)s,
    %(jpck)s,
    %(jpm_info)s, %(jpm_cnt)s,
    %(is_no)s, %(is_chi)s, %(updated_at)s
)
ON CONFLICT (ky, qh_ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay, dot=EXCLUDED.dot,
    n1=EXCLUDED.n1, n2=EXCLUDED.n2, n3=EXCLUDED.n3,
    n4=EXCLUDED.n4, n5=EXCLUDED.n5, n6=EXCLUDED.n6,
    dd_cnt=EXCLUDED.dd_cnt, dd_amt=EXCLUDED.dd_amt,
    g1_cnt=EXCLUDED.g1_cnt, g1_amt=EXCLUDED.g1_amt,
    g2_cnt=EXCLUDED.g2_cnt, g2_amt=EXCLUDED.g2_amt,
    g3_cnt=EXCLUDED.g3_cnt, g3_amt=EXCLUDED.g3_amt,
    g4_cnt=EXCLUDED.g4_cnt, g4_amt=EXCLUDED.g4_amt,
    g5_cnt=EXCLUDED.g5_cnt, g5_amt=EXCLUDED.g5_amt,
    kk_cnt=EXCLUDED.kk_cnt, kk_amt=EXCLUDED.kk_amt,
    dec0=EXCLUDED.dec0, dec1=EXCLUDED.dec1,
    dec2=EXCLUDED.dec2, dec3=EXCLUDED.dec3,
    dbx=EXCLUDED.dbx, dbdd=EXCLUDED.dbdd,
    dd=EXCLUDED.dd, sc=EXCLUDED.sc, cam=EXCLUDED.cam,
    snt=EXCLUDED.snt, snt_cnt=EXCLUDED.snt_cnt,
    xx=EXCLUDED.xx, ke=EXCLUDED.ke,
    t1=EXCLUDED.t1, g0=EXCLUDED.g0, p1=EXCLUDED.p1,
    mod=EXCLUDED.mod, sum=EXCLUDED.sum,
    level=EXCLUDED.level, level_cnt=EXCLUDED.level_cnt,
    cl5=EXCLUDED.cl5,     cl5_cnt=EXCLUDED.cl5_cnt,
    jpp=EXCLUDED.jpp,
    qh_hit=EXCLUDED.qh_hit, qhl=EXCLUDED.qhl, qhc=EXCLUDED.qhc,
    jpck=EXCLUDED.jpck,
    jpm_info=EXCLUDED.jpm_info, jpm_cnt=EXCLUDED.jpm_cnt,
    is_no=EXCLUDED.is_no, is_chi=EXCLUDED.is_chi,
    updated_at=EXCLUDED.updated_at;
"""

# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Update l535kqdetail from l535kq")
    parser.add_argument("--n_ky",  type=int, default=0,  help="So ky moi nhat (0 = tat ca)")
    parser.add_argument("--qh_ky", type=int, default=20, help="Tham so QH ky (mac dinh: 20)")
    args = parser.parse_args()

    n_ky  = args.n_ky
    qh_ky = args.qh_ky

    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] Bat dau "
          f"(n_ky={'ALL' if n_ky == 0 else n_ky}, qh_ky={qh_ky})")

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur  = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    try:
        # 1. Lay toan bo lich su DESC
        cur.execute("SELECT * FROM public.l535kq ORDER BY ky DESC")
        all_rows = list(cur.fetchall())
        print(f"  → Tong ky trong l535kq: {len(all_rows)}")

        # 2. Display range
        display_rows = all_rows[:n_ky] if n_ky > 0 else all_rows
        print(f"  → Se xu ly: {len(display_rows)} ky")

        # 3. Pre-compute cache (get_n15 da co parse_num nen an toan)
        level_cache = [compute_level(get_n15(r)) for r in all_rows]
        cl5_cache   = [compute_cl5(get_n15(r))   for r in all_rows]

        # 4. Upsert tung row
        upsert_count = 0
        for i, row in enumerate(display_rows):
            ky_str     = (row["ky"] or "").strip()
            global_idx = next(
                (j for j, r in enumerate(all_rows) if (r["ky"] or "").strip() == ky_str),
                i
            )
            prev_row = all_rows[global_idx + 1] if global_idx + 1 < len(all_rows) else None
            prev_n15 = get_n15(prev_row) if prev_row else []

            detail = build_detail_row(
                row, prev_n15, all_rows, global_idx, qh_ky,
                level_cache, cl5_cache
            )
            cur.execute(UPSERT_SQL, detail)
            upsert_count += 1

            if upsert_count % 50 == 0:
                conn.commit()
                print(f"  → Commit {upsert_count}/{len(display_rows)}...")

        conn.commit()
        print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] Hoan thanh! "
              f"Upsert {upsert_count} ky (qh_ky={qh_ky}).")

    except Exception as e:
        conn.rollback()
        print(f"[ERROR] {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()