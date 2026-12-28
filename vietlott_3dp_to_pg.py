"""
Vietlott Max 3D Pro - Scrape & Insert PostgreSQL
Bang: public.m3dpkq

Cach dung:
  python vietlott_3dp_to_pg.py --latest --dry-run
  python vietlott_3dp_to_pg.py --ky 00823
  python vietlott_3dp_to_pg.py --from 815 --to 823
  python vietlott_3dp_to_pg.py --sync
  python vietlott_3dp_to_pg.py --html trang.html --dry-run
"""

import io
import sys

import pg_m3dp_to_gs
import vietlott_3d_common as common

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PAGE_URL = "https://vietlott.vn/vi/san-pham/max-3d-pro.html"

UPSERT_SQL = """
INSERT INTO public.m3dpkq (
    thu, ngay, ky, db, g1, g2, g3,
    db_cnt, db_amt, gp_cnt, gp_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt, g4_cnt, g4_amt,
    g5_cnt, g5_amt, g6_cnt, g6_amt
) VALUES (
    %(thu)s, %(ngay)s, %(ky)s, %(db)s, %(g1)s, %(g2)s, %(g3)s,
    %(db_cnt)s, %(db_amt)s, %(gp_cnt)s, %(gp_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s, %(g4_cnt)s, %(g4_amt)s,
    %(g5_cnt)s, %(g5_amt)s, %(g6_cnt)s, %(g6_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay,
    db=EXCLUDED.db,
    g1=EXCLUDED.g1, g2=EXCLUDED.g2, g3=EXCLUDED.g3,
    db_cnt=EXCLUDED.db_cnt, gp_cnt=EXCLUDED.gp_cnt,
    g1_cnt=EXCLUDED.g1_cnt, g2_cnt=EXCLUDED.g2_cnt,
    g3_cnt=EXCLUDED.g3_cnt, g4_cnt=EXCLUDED.g4_cnt,
    g5_cnt=EXCLUDED.g5_cnt, g6_cnt=EXCLUDED.g6_cnt;
"""


def main():
    common.run("Max 3D Pro", PAGE_URL, "m3Pro", "public.m3dpkq", UPSERT_SQL, "debug_3dp.html")


if __name__ == "__main__":
    main()
    if "--dry-run" not in sys.argv:
        pg_m3dp_to_gs.main()
