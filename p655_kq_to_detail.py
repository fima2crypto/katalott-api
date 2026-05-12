"""
p655_kq_to_detail.py
────────────────────
Doc du lieu tu public.p655kq, tinh toan toan bo chi so,
upsert vao public.p655kqdetail.

Bao gom cac cot Mega M645 va Lotto L535 gan nhat truoc tung ky P655:
  - Mega M645 : lay ky co ngay < ngay_p655
    (ca P655 va M645 deu xo luc 18h, nen phai lay ngay TRUOC)
  - Lotto L535: lay ky co ngay = ngay_p655 va dot = '1'
    (L535 dot 1 xo luc 13h, truoc P655 18h cung ngay)

Usage:
    python p655_kq_to_detail.py [--n_ky 50] [--qh_ky 20]

    --n_ky   : so ky moi nhat can update (mac dinh: 0 = tat ca)
    --qh_ky  : tham so QH ky de tinh QHL (mac dinh: 20)
"""

import argparse
import os
import psycopg2
import psycopg2.extras
from datetime import datetime, timezone, date

# ── constants ─────────────────────────────────────────────────────────────────

PRIMES   = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53}
ALL_NUMS = list(range(1, 56))   # P655: so tu 1..55

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://postgres:bin@localhost:5432/katalott"
)

# ── parse helpers ─────────────────────────────────────────────────────────────

def parse_num(v) -> int:
    if v is None:          return 0
    if isinstance(v, int): return v
    s = str(v).strip()
    return int(s) if s else 0

def is_even(n: int) -> bool:
    return n % 2 == 0

def get_n16(row) -> list:
    """Lay 6 so chinh N1-N6 cua P655."""
    return [
        parse_num(row["n1"]), parse_num(row["n2"]), parse_num(row["n3"]),
        parse_num(row["n4"]), parse_num(row["n5"]), parse_num(row["n6"]),
    ]

def get_n7(row) -> int:
    """Lay so bonus N7 cua P655."""
    return parse_num(row["n7"])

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

def compute_dec(n16: list) -> str:
    """
    P655 so tu 1-55 => 6 thap phan:
      dec0: 1-9, dec1: 10-19, dec2: 20-29,
      dec3: 30-39, dec4: 40-49, dec5: 50-55
    Tra ve chuoi 6 ky tu, vi du '110100'.
    """
    return "".join(
        str(sum(1 for n in n16 if n // 10 == d))
        for d in range(6)
    )

def compute_cl6(n16: list) -> str:
    """Chan/Le cua 6 so chinh."""
    return "".join("C" if is_even(n) else "L" for n in n16)

def compute_dbx(n7: int) -> str | None:
    """Nhom bonus N7: X(1-4), Y(5-8), Z(9+). None neu n7=0."""
    if not n7:        return None
    if 1 <= n7 <= 4:  return "X"
    if 5 <= n7 <= 8:  return "Y"
    return "Z"

def compute_pattern_cnt(val: str, cache: list, idx: int):
    for j in range(idx + 1, len(cache)):
        if cache[j] == val:
            return j - idx
    return None

def compute_jpp(n16: list, all_rows: list, idx: int):
    target = set(n16)
    union  = set()
    for j in range(idx + 1, len(all_rows)):
        for n in get_n16(all_rows[j]):
            union.add(n)
        if target.issubset(union):
            return j - idx
    return None

def compute_qhl(all_rows: list, idx: int, qh_ky: int) -> list:
    seen = set()
    end  = min(idx + qh_ky, len(all_rows) - 1)
    for j in range(idx + 1, end + 1):
        for n in get_n16(all_rows[j]):
            seen.add(n)
    return [n for n in ALL_NUMS if n not in seen]

def compute_jpck(all_rows: list, idx: int) -> int:
    """Dem so ky tu jackpot (jp1_cnt > 0) gan nhat."""
    for j in range(idx, len(all_rows)):
        if get_int(all_rows[j], "jp1_cnt") > 0:
            return j - idx
    return len(all_rows) - idx

def compute_jpmatch(n16: list, all_rows: list, idx: int):
    target   = set(n16)
    best_cnt = 0
    best_j   = -1
    for j in range(idx + 1, len(all_rows)):
        cnt = sum(1 for n in get_n16(all_rows[j]) if n in target)
        if cnt > best_cnt:
            best_cnt = cnt
            best_j   = j
    if best_j == -1:
        return None, 0
    r    = all_rows[best_j]
    ky   = (r["ky"] or "").strip()
    nums = get_n16(r)
    lech = best_j - idx
    return f"{lech} ({ky}: {'-'.join(map(str, nums))})", best_cnt

def compute_stats(n16: list, n7: int, prev_n16: list) -> dict:
    # Phan bo thap phan (6 nhom)
    dec0 = sum(1 for n in n16 if n // 10 == 0)
    dec1 = sum(1 for n in n16 if n // 10 == 1)
    dec2 = sum(1 for n in n16 if n // 10 == 2)
    dec3 = sum(1 for n in n16 if n // 10 == 3)
    dec4 = sum(1 for n in n16 if n // 10 == 4)
    dec5 = sum(1 for n in n16 if n // 10 == 5)   # 50-55

    # dd: Chan/Le cua vi tri dau (N1) va cuoi (N6)
    dd   = ("C" if is_even(n16[0]) else "L") + ("C" if is_even(n16[5]) else "L")
    dbx  = compute_dbx(n7)
    dbdd = ("C" if is_even(n7) else "L") if n7 else None
    sc   = sum(1 for n in n16 if is_even(n))

    # Chuc khong xuat hien (0-5)
    present_decs = {n // 10 for n in n16}
    cam = ",".join(str(d) for d in range(6) if d not in present_decs)

    snt     = [n for n in n16 if n in PRIMES]
    snt_cnt = len(snt)

    # So dac biet: 11, 22, 33, 44, 55
    xx = ",".join(str(d) for d in [11, 22, 33, 44, 55] if d in n16)

    ke  = compute_ke(n16)
    mod = compute_mod(n16)
    sm  = sum(n16)

    n16_set = set(n16)
    t1 = sum(1 for p in prev_n16 if (p - 1) in n16_set)
    g0 = sum(1 for p in prev_n16 if p       in n16_set)
    p1 = sum(1 for p in prev_n16 if (p + 1) in n16_set)

    return dict(
        dec0=dec0, dec1=dec1, dec2=dec2, dec3=dec3, dec4=dec4, dec5=dec5,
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

# ── Mega / Lotto lookup ───────────────────────────────────────────────────────

def load_mega_rows(cur) -> list:
    """
    Lay toan bo M645KQ tu DB, sap xep DESC (moi nhat truoc).
    M645: 6 so chinh N1-N6, khong co bonus.
    """
    cur.execute("""
        SELECT thu, ngay, ky, n1, n2, n3, n4, n5, n6
        FROM public.m645kq
        ORDER BY ky DESC
    """)
    return list(cur.fetchall())

def load_lotto_rows(cur) -> list:
    """
    Lay toan bo L535KQ tu DB, sap xep DESC (moi nhat truoc).
    L535: 5 so chinh N1-N5, bonus N6. Co cot dot (1=13h, 2=21h).
    """
    cur.execute("""
        SELECT thu, ngay, dot, ky, n1, n2, n3, n4, n5, n6
        FROM public.l535kq
        ORDER BY ky DESC
    """)
    return list(cur.fetchall())

def find_prev_mega(mega_rows_desc: list, p655_ngay: date) -> dict | None:
    """
    Tim ky M645 gan nhat co ngay < p655_ngay.
    Ca P655 va M645 deu xo luc 18h, nen phai lay ngay TRUOC.
    """
    for r in mega_rows_desc:
        r_ngay = r["ngay"]
        if isinstance(r_ngay, str):
            r_ngay = date.fromisoformat(r_ngay)
        if r_ngay < p655_ngay:
            return r
    return None

def find_lotto_dot1(lotto_rows_desc: list, p655_ngay: date) -> dict | None:
    """
    Tim ky L535 dot 1 (13h) cung ngay voi P655.
    L535 dot 1 xo luc 13h < P655 18h => hop le.
    """
    for r in lotto_rows_desc:
        r_ngay = r["ngay"]
        if isinstance(r_ngay, str):
            r_ngay = date.fromisoformat(r_ngay)
        dot = (r["dot"] or "").strip()
        if r_ngay == p655_ngay and dot == "1":
            return r
    return None

def extract_mega_fields(mg_row) -> dict:
    """Trich cac truong Mega M645 (6 so chinh, khong bonus)."""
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

def extract_lotto_fields(lo_row) -> dict:
    """Trich cac truong Lotto L535 (N1-N5 chinh + N6 bonus)."""
    if lo_row is None:
        return dict(
            lothu=None, longay=None, loky=None,
            lon1=None, lon2=None, lon3=None,
            lon4=None, lon5=None, lon6=None,
        )
    return dict(
        lothu  = (lo_row["thu"] or "").strip() or None,
        longay = lo_row["ngay"],
        loky   = (lo_row["ky"]  or "").strip() or None,
        lon1   = parse_num(lo_row["n1"]),
        lon2   = parse_num(lo_row["n2"]),
        lon3   = parse_num(lo_row["n3"]),
        lon4   = parse_num(lo_row["n4"]),
        lon5   = parse_num(lo_row["n5"]),
        lon6   = parse_num(lo_row["n6"]),   # bonus L535
    )

# ── build detail row ──────────────────────────────────────────────────────────

def build_detail_row(row, prev_n16, all_rows, idx, qh_ky,
                     dec_cache, cl6_cache,
                     mega_rows_desc, lotto_rows_desc) -> dict:
    n16 = get_n16(row)
    n7  = get_n7(row)

    stats   = compute_stats(n16, n7, prev_n16)
    dec     = compute_dec(n16)
    cl6     = compute_cl6(n16)
    dec_ck  = compute_pattern_cnt(dec, dec_cache, idx)
    cl6_ck  = compute_pattern_cnt(cl6, cl6_cache, idx)
    jpp     = compute_jpp(n16, all_rows, idx)
    qhl     = compute_qhl(all_rows, idx, qh_ky)
    qh_set  = set(qhl)
    qh_hit  = sorted(n for n in n16 if n in qh_set)
    qhc     = len(qhl)
    jpck    = compute_jpck(all_rows, idx)
    jpm_info, jpm_cnt = compute_jpmatch(n16, all_rows, idx)

    is_jp  = get_int(row, "jp1_cnt") > 0
    is_day = row["ngay"].day in n16

    # ── Mega / Lotto gan nhat truoc ky nay ──
    p655_ngay = row["ngay"]
    if isinstance(p655_ngay, str):
        p655_ngay = date.fromisoformat(p655_ngay)

    mg_row = find_prev_mega(mega_rows_desc, p655_ngay)
    lo_row = find_lotto_dot1(lotto_rows_desc, p655_ngay)

    mega_fields  = extract_mega_fields(mg_row)
    lotto_fields = extract_lotto_fields(lo_row)

    return dict(
        ky      = (row["ky"] or "").strip(),
        qh_ky   = qh_ky,
        thu     = (row["thu"] or "").strip() or None,
        ngay    = row["ngay"],
        # ket qua
        n1=n16[0], n2=n16[1], n3=n16[2],
        n4=n16[3], n5=n16[4], n6=n16[5],
        n7=n7,
        # giai thuong (p655 dung jp1/jp2, g1-g3)
        jp1_cnt=get_int(row,"jp1_cnt"), jp1_amt=get_int(row,"jp1_amt"),
        jp2_cnt=get_int(row,"jp2_cnt"), jp2_amt=get_int(row,"jp2_amt"),
        g1_cnt=get_int(row,"g1_cnt"),   g1_amt=get_int(row,"g1_amt"),
        g2_cnt=get_int(row,"g2_cnt"),   g2_amt=get_int(row,"g2_amt"),
        g3_cnt=get_int(row,"g3_cnt"),   g3_amt=get_int(row,"g3_amt"),
        # thong ke
        **stats,
        dec=dec,   dec_ck=dec_ck,
        cl6=cl6,   cl6_ck=cl6_ck,
        jpp=jpp,
        qh_hit=",".join(map(str, qh_hit)) if qh_hit else None,
        qhl   =",".join(map(str, qhl))    if qhl    else None,
        qhc   =qhc,
        jpck  =jpck,
        jpm_info=jpm_info,
        jpm_cnt =jpm_cnt,
        is_jp =is_jp,
        is_day=is_day,
        **mega_fields,
        **lotto_fields,
        updated_at=datetime.now(timezone.utc),
    )

# ── upsert SQL ────────────────────────────────────────────────────────────────

UPSERT_SQL = """
INSERT INTO public.p655kqdetail (
    thu, ngay, ky, qh_ky,
    n1, n2, n3, n4, n5, n6, n7,
    jp1_cnt, jp1_amt, jp2_cnt, jp2_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt, g3_cnt, g3_amt,
    dec0, dec1, dec2, dec3, dec4, dec5,
    dd, dbx, dbdd, sc, cam,
    snt, snt_cnt, xx, ke,
    t1, g0, p1, mod, sum,
    dec, dec_ck,
    cl6, cl6_ck,
    jpp,
    qh_hit, qhl, qhc,
    jpck,
    jpm_info, jpm_cnt,
    is_jp, is_day,
    mgthu, mgngay, mgky, mgn1, mgn2, mgn3, mgn4, mgn5, mgn6,
    lothu, longay, loky, lon1, lon2, lon3, lon4, lon5, lon6,
    updated_at
) VALUES (
    %(thu)s, %(ngay)s, %(ky)s, %(qh_ky)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s, %(n7)s,
    %(jp1_cnt)s, %(jp1_amt)s, %(jp2_cnt)s, %(jp2_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s, %(g3_cnt)s, %(g3_amt)s,
    %(dec0)s, %(dec1)s, %(dec2)s, %(dec3)s, %(dec4)s, %(dec5)s,
    %(dd)s, %(dbx)s, %(dbdd)s, %(sc)s, %(cam)s,
    %(snt)s, %(snt_cnt)s, %(xx)s, %(ke)s,
    %(t1)s, %(g0)s, %(p1)s, %(mod)s, %(sum)s,
    %(dec)s, %(dec_ck)s,
    %(cl6)s, %(cl6_ck)s,
    %(jpp)s,
    %(qh_hit)s, %(qhl)s, %(qhc)s,
    %(jpck)s,
    %(jpm_info)s, %(jpm_cnt)s,
    %(is_jp)s, %(is_day)s,
    %(mgthu)s, %(mgngay)s, %(mgky)s, %(mgn1)s, %(mgn2)s, %(mgn3)s, %(mgn4)s, %(mgn5)s, %(mgn6)s,
    %(lothu)s, %(longay)s, %(loky)s, %(lon1)s, %(lon2)s, %(lon3)s, %(lon4)s, %(lon5)s, %(lon6)s,
    %(updated_at)s
)
ON CONFLICT (ky, qh_ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay,
    n1=EXCLUDED.n1, n2=EXCLUDED.n2, n3=EXCLUDED.n3,
    n4=EXCLUDED.n4, n5=EXCLUDED.n5, n6=EXCLUDED.n6, n7=EXCLUDED.n7,
    jp1_cnt=EXCLUDED.jp1_cnt, jp1_amt=EXCLUDED.jp1_amt,
    jp2_cnt=EXCLUDED.jp2_cnt, jp2_amt=EXCLUDED.jp2_amt,
    g1_cnt=EXCLUDED.g1_cnt, g1_amt=EXCLUDED.g1_amt,
    g2_cnt=EXCLUDED.g2_cnt, g2_amt=EXCLUDED.g2_amt,
    g3_cnt=EXCLUDED.g3_cnt, g3_amt=EXCLUDED.g3_amt,
    dec0=EXCLUDED.dec0, dec1=EXCLUDED.dec1,
    dec2=EXCLUDED.dec2, dec3=EXCLUDED.dec3,
    dec4=EXCLUDED.dec4, dec5=EXCLUDED.dec5,
    dd=EXCLUDED.dd, dbx=EXCLUDED.dbx, dbdd=EXCLUDED.dbdd,
    sc=EXCLUDED.sc, cam=EXCLUDED.cam,
    snt=EXCLUDED.snt, snt_cnt=EXCLUDED.snt_cnt,
    xx=EXCLUDED.xx, ke=EXCLUDED.ke,
    t1=EXCLUDED.t1, g0=EXCLUDED.g0, p1=EXCLUDED.p1,
    mod=EXCLUDED.mod, sum=EXCLUDED.sum,
    dec=EXCLUDED.dec, dec_ck=EXCLUDED.dec_ck,
    cl6=EXCLUDED.cl6, cl6_ck=EXCLUDED.cl6_ck,
    jpp=EXCLUDED.jpp,
    qh_hit=EXCLUDED.qh_hit, qhl=EXCLUDED.qhl, qhc=EXCLUDED.qhc,
    jpck=EXCLUDED.jpck,
    jpm_info=EXCLUDED.jpm_info, jpm_cnt=EXCLUDED.jpm_cnt,
    is_jp=EXCLUDED.is_jp, is_day=EXCLUDED.is_day,
    mgthu=EXCLUDED.mgthu, mgngay=EXCLUDED.mgngay, mgky=EXCLUDED.mgky,
    mgn1=EXCLUDED.mgn1, mgn2=EXCLUDED.mgn2, mgn3=EXCLUDED.mgn3,
    mgn4=EXCLUDED.mgn4, mgn5=EXCLUDED.mgn5, mgn6=EXCLUDED.mgn6,
    lothu=EXCLUDED.lothu, longay=EXCLUDED.longay, loky=EXCLUDED.loky,
    lon1=EXCLUDED.lon1, lon2=EXCLUDED.lon2, lon3=EXCLUDED.lon3,
    lon4=EXCLUDED.lon4, lon5=EXCLUDED.lon5, lon6=EXCLUDED.lon6,
    updated_at=EXCLUDED.updated_at;
"""

# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Update p655kqdetail from p655kq")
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
        # 1. Lay toan bo lich su P655 DESC
        cur.execute("SELECT * FROM public.p655kq ORDER BY ky DESC")
        all_rows = list(cur.fetchall())
        print(f"  → Tong ky trong p655kq: {len(all_rows)}")

        # 2. Lay toan bo Mega va Lotto DESC
        mega_rows_desc  = load_mega_rows(cur)
        lotto_rows_desc = load_lotto_rows(cur)
        print(f"  → Tong ky Mega : {len(mega_rows_desc)}")
        print(f"  → Tong ky Lotto: {len(lotto_rows_desc)}")

        # 3. Display range
        display_rows = all_rows[:n_ky] if n_ky > 0 else all_rows
        print(f"  → Se xu ly: {len(display_rows)} ky")

        # 4. Pre-compute cache
        dec_cache = [compute_dec(get_n16(r)) for r in all_rows]
        cl6_cache = [compute_cl6(get_n16(r)) for r in all_rows]

        # 5. Upsert tung row
        upsert_count = 0
        for i, row in enumerate(display_rows):
            ky_str     = (row["ky"] or "").strip()
            global_idx = next(
                (j for j, r in enumerate(all_rows) if (r["ky"] or "").strip() == ky_str),
                i
            )
            prev_row = all_rows[global_idx + 1] if global_idx + 1 < len(all_rows) else None
            prev_n16 = get_n16(prev_row) if prev_row else []

            detail = build_detail_row(
                row, prev_n16, all_rows, global_idx, qh_ky,
                dec_cache, cl6_cache,
                mega_rows_desc, lotto_rows_desc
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