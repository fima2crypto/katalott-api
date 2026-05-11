"""
update_testl535kqdetail.py
──────────────────────
Doc du lieu tu public.l535kq, tinh toan toan bo chi so,
upsert vao public.testl535kqdetail.

Bao gom cac cot Mega M645 va Power P655 gan nhat truoc tung ky L535:
  - Dot 1 (13h): lay ky Mega/Power co ngay < ngay_l535
  - Dot 2 (21h): lay ky Mega/Power co ngay <= ngay_l535
    (vi Mega/Power xo luc 18h, truoc dot 2)

Usage:
    python update_testl535kqdetail.py [--n_ky 50] [--qh_ky 20]

    --n_ky   : so ky moi nhat can update (mac dinh: 0 = tat ca)
    --qh_ky  : tham so QH ky de tinh QHL (mac dinh: 20)
"""

import argparse
import os
import psycopg2
import psycopg2.extras
from datetime import datetime, timezone, date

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

def compute_dec(n15: list) -> str:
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

    xx = ",".join(str(d) for d in [11, 22, 33] if d in n15)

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
        xx=xx or None,
        ke=ke,
        mod=mod or None,
        sum=sm,
        t1=t1, g0=g0, p1=p1,
    )

# ── Mega / Power lookup ───────────────────────────────────────────────────────

def load_mega_rows(cur) -> list:
    """
    Lay toan bo M645KQ tu DB, sap xep DESC (moi nhat truoc).
    Moi row: thu, ngay, ky, n1..n6
    """
    cur.execute("""
        SELECT thu, ngay, ky, n1, n2, n3, n4, n5, n6
        FROM public.m645kq
        ORDER BY ky DESC
    """)
    return list(cur.fetchall())

def load_power_rows(cur) -> list:
    """
    Lay toan bo P655KQ tu DB, sap xep DESC (moi nhat truoc).
    Moi row: thu, ngay, ky, n1..n7
    """
    cur.execute("""
        SELECT thu, ngay, ky, n1, n2, n3, n4, n5, n6, n7
        FROM public.p655kq
        ORDER BY ky DESC
    """)
    return list(cur.fetchall())

def find_prev_ky(sorted_rows_desc: list, l535_ngay: date, dot: str) -> dict | None:
    """
    Tim ky Mega hoac Power gan nhat TRUOC ky L535.

    Logic:
      - Dot 1 (13h): lay ky co ngay < l535_ngay
        (Mega/Power xo 18h, chua co ket qua truoc 13h cung ngay)
      - Dot 2 (21h): lay ky co ngay <= l535_ngay
        (Mega/Power xo 18h, da co ket qua truoc 21h cung ngay)

    sorted_rows_desc: list sap xep DESC theo ky (moi nhat truoc).
    Tra ve row dau tien thoa man, hoac None.
    """
    dot_str = (dot or "").strip()
    for r in sorted_rows_desc:
        r_ngay = r["ngay"]
        if isinstance(r_ngay, str):
            r_ngay = date.fromisoformat(r_ngay)
        if dot_str == "1":
            if r_ngay < l535_ngay:
                return r
        else:  # dot 2
            if r_ngay <= l535_ngay:
                return r
    return None

def extract_mega_fields(mg_row) -> dict:
    """Trich cac truong Mega tu row M645KQ."""
    if mg_row is None:
        return dict(
            mgthu=None, mgngay=None, mgky=None,
            mgn1=None, mgn2=None, mgn3=None,
            mgn4=None, mgn5=None, mgn6=None,
        )
    return dict(
        mgthu  = (mg_row["thu"] or "").strip() or None,
        mgngay = mg_row["ngay"],
        mgky   = (mg_row["ky"]  or "").strip() or None,
        mgn1   = parse_num(mg_row["n1"]),
        mgn2   = parse_num(mg_row["n2"]),
        mgn3   = parse_num(mg_row["n3"]),
        mgn4   = parse_num(mg_row["n4"]),
        mgn5   = parse_num(mg_row["n5"]),
        mgn6   = parse_num(mg_row["n6"]),
    )

def extract_power_fields(pw_row) -> dict:
    """Trich cac truong Power tu row P655KQ."""
    if pw_row is None:
        return dict(
            pwthu=None, pwngay=None, pwky=None,
            pwn1=None, pwn2=None, pwn3=None,
            pwn4=None, pwn5=None, pwn6=None, pwn7=None,
        )
    return dict(
        pwthu  = (pw_row["thu"] or "").strip() or None,
        pwngay = pw_row["ngay"],
        pwky   = (pw_row["ky"]  or "").strip() or None,
        pwn1   = parse_num(pw_row["n1"]),
        pwn2   = parse_num(pw_row["n2"]),
        pwn3   = parse_num(pw_row["n3"]),
        pwn4   = parse_num(pw_row["n4"]),
        pwn5   = parse_num(pw_row["n5"]),
        pwn6   = parse_num(pw_row["n6"]),
        pwn7   = parse_num(pw_row["n7"]),
    )

# ── build detail row ──────────────────────────────────────────────────────────

def build_detail_row(row, prev_n15, all_rows, idx, qh_ky,
                     dec_cache, cl5_cache,
                     mega_rows_desc, power_rows_desc) -> dict:
    n15 = get_n15(row)
    n6  = get_n6(row)

    stats   = compute_stats(n15, n6, prev_n15)
    dec     = compute_dec(n15)
    cl5     = compute_cl5(n15)
    dec_ck  = compute_pattern_cnt(dec, dec_cache, idx)
    cl5_ck  = compute_pattern_cnt(cl5, cl5_cache, idx)
    jpp     = compute_jpp(n15, all_rows, idx)
    qhl     = compute_qhl(all_rows, idx, qh_ky)
    qh_set  = set(qhl)
    qh_hit  = sorted(n for n in n15 if n in qh_set)
    qhc     = len(qhl)
    jpck    = compute_jpck(all_rows, idx)
    jpm_info, jpm_cnt = compute_jpmatch(n15, all_rows, idx)

    is_jp   = get_int(row, "dd_cnt") > 0
    is_chia = get_int(row, "dd_cnt") == -1
    is_day  = row["ngay"].day in [int(x) for x in n15]

    # ── Mega / Power gan nhat truoc ky nay ──
    l535_ngay = row["ngay"]
    if isinstance(l535_ngay, str):
        l535_ngay = date.fromisoformat(l535_ngay)
    dot = (row["dot"] or "").strip()

    mg_row = find_prev_ky(mega_rows_desc,  l535_ngay, dot)
    pw_row = find_prev_ky(power_rows_desc, l535_ngay, dot)

    mega_fields  = extract_mega_fields(mg_row)
    power_fields = extract_power_fields(pw_row)

    return dict(
        ky      = (row["ky"] or "").strip(),
        qh_ky   = qh_ky,
        thu     = (row["thu"] or "").strip() or None,
        ngay    = row["ngay"],
        dot     = dot or None,
        n1=n15[0], n2=n15[1], n3=n15[2], n4=n15[3], n5=n15[4], n6=n6,
        dd_cnt=get_int(row,"dd_cnt"), dd_amt=get_int(row,"dd_amt"),
        g1_cnt=get_int(row,"g1_cnt"), g1_amt=get_int(row,"g1_amt"),
        g2_cnt=get_int(row,"g2_cnt"), g2_amt=get_int(row,"g2_amt"),
        g3_cnt=get_int(row,"g3_cnt"), g3_amt=get_int(row,"g3_amt"),
        g4_cnt=get_int(row,"g4_cnt"), g4_amt=get_int(row,"g4_amt"),
        g5_cnt=get_int(row,"g5_cnt"), g5_amt=get_int(row,"g5_amt"),
        kk_cnt=get_int(row,"kk_cnt"), kk_amt=get_int(row,"kk_amt"),
        **stats,
        dec=dec,   dec_ck=dec_ck,
        cl5=cl5,   cl5_ck=cl5_ck,
        jpp=jpp,
        qh_hit=",".join(map(str, qh_hit)) if qh_hit else None,
        qhl   =",".join(map(str, qhl))    if qhl    else None,
        qhc   =qhc,
        jpck  =jpck,
        jpm_info=jpm_info,
        jpm_cnt =jpm_cnt,
        is_jp =is_jp,
        is_chia=is_chia,
        is_day=is_day,
        **mega_fields,
        **power_fields,
        updated_at=datetime.now(timezone.utc),
    )

# ── upsert SQL ────────────────────────────────────────────────────────────────

UPSERT_SQL = """
INSERT INTO public.testl535kqdetail (
    thu, ngay, dot, ky,
    n1, n2, n3, n4, n5, n6,
    dd_cnt, dd_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt, g3_cnt, g3_amt,
    g4_cnt, g4_amt, g5_cnt, g5_amt, kk_cnt, kk_amt,
    dec0, dec1, dec2, dec3,
    dbx, dbdd, dd, sc, cam,
    snt, snt_cnt, xx, ke,
    t1, g0, p1, mod, sum,
    dec, dec_ck,
    cl5, cl5_ck,
    jpp,
    qh_ky, qh_hit, qhl, qhc,
    jpck,
    jpm_info, jpm_cnt,
    is_jp, is_chia, is_day,
    mgthu, mgngay, mgky, mgn1, mgn2, mgn3, mgn4, mgn5, mgn6,
    pwthu, pwngay, pwky, pwn1, pwn2, pwn3, pwn4, pwn5, pwn6, pwn7,
    updated_at
) VALUES (
    %(thu)s, %(ngay)s, %(dot)s, %(ky)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s,
    %(dd_cnt)s, %(dd_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s, %(g3_cnt)s, %(g3_amt)s,
    %(g4_cnt)s, %(g4_amt)s, %(g5_cnt)s, %(g5_amt)s, %(kk_cnt)s, %(kk_amt)s,
    %(dec0)s, %(dec1)s, %(dec2)s, %(dec3)s,
    %(dbx)s, %(dbdd)s, %(dd)s, %(sc)s, %(cam)s,
    %(snt)s, %(snt_cnt)s, %(xx)s, %(ke)s,
    %(t1)s, %(g0)s, %(p1)s, %(mod)s, %(sum)s,
    %(dec)s, %(dec_ck)s,
    %(cl5)s, %(cl5_ck)s,
    %(jpp)s,
    %(qh_ky)s, %(qh_hit)s, %(qhl)s, %(qhc)s,
    %(jpck)s,
    %(jpm_info)s, %(jpm_cnt)s,
    %(is_jp)s, %(is_chia)s, %(is_day)s,
    %(mgthu)s, %(mgngay)s, %(mgky)s, %(mgn1)s, %(mgn2)s, %(mgn3)s, %(mgn4)s, %(mgn5)s, %(mgn6)s,
    %(pwthu)s, %(pwngay)s, %(pwky)s, %(pwn1)s, %(pwn2)s, %(pwn3)s, %(pwn4)s, %(pwn5)s, %(pwn6)s, %(pwn7)s,
    %(updated_at)s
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
    dec=EXCLUDED.dec, dec_ck=EXCLUDED.dec_ck,
    cl5=EXCLUDED.cl5, cl5_ck=EXCLUDED.cl5_ck,
    jpp=EXCLUDED.jpp,
    qh_hit=EXCLUDED.qh_hit, qhl=EXCLUDED.qhl, qhc=EXCLUDED.qhc,
    jpck=EXCLUDED.jpck,
    jpm_info=EXCLUDED.jpm_info, jpm_cnt=EXCLUDED.jpm_cnt,
    is_jp=EXCLUDED.is_jp, is_chia=EXCLUDED.is_chia, is_day=EXCLUDED.is_day,
    mgthu=EXCLUDED.mgthu, mgngay=EXCLUDED.mgngay, mgky=EXCLUDED.mgky,
    mgn1=EXCLUDED.mgn1, mgn2=EXCLUDED.mgn2, mgn3=EXCLUDED.mgn3,
    mgn4=EXCLUDED.mgn4, mgn5=EXCLUDED.mgn5, mgn6=EXCLUDED.mgn6,
    pwthu=EXCLUDED.pwthu, pwngay=EXCLUDED.pwngay, pwky=EXCLUDED.pwky,
    pwn1=EXCLUDED.pwn1, pwn2=EXCLUDED.pwn2, pwn3=EXCLUDED.pwn3,
    pwn4=EXCLUDED.pwn4, pwn5=EXCLUDED.pwn5, pwn6=EXCLUDED.pwn6, pwn7=EXCLUDED.pwn7,
    updated_at=EXCLUDED.updated_at;
"""

# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Update testl535kqdetail from l535kq")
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
        # 1. Lay toan bo lich su L535 DESC
        cur.execute("SELECT * FROM public.l535kq ORDER BY ky DESC")
        all_rows = list(cur.fetchall())
        print(f"  → Tong ky trong l535kq: {len(all_rows)}")

        # 2. Lay toan bo Mega va Power DESC
        mega_rows_desc  = load_mega_rows(cur)
        power_rows_desc = load_power_rows(cur)
        print(f"  → Tong ky Mega : {len(mega_rows_desc)}")
        print(f"  → Tong ky Power: {len(power_rows_desc)}")

        # 3. Display range
        display_rows = all_rows[:n_ky] if n_ky > 0 else all_rows
        print(f"  → Se xu ly: {len(display_rows)} ky")

        # 4. Pre-compute cache
        dec_cache = [compute_dec(get_n15(r)) for r in all_rows]
        cl5_cache = [compute_cl5(get_n15(r)) for r in all_rows]

        # 5. Upsert tung row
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
                dec_cache, cl5_cache,
                mega_rows_desc, power_rows_desc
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