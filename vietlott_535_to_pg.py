"""
Vietlott Lotto 5/35 - Scrape & Insert PostgreSQL
Bang: public.l535kq

dot: 5/35 quay 2 lan/ngay -> tinh tu ky: le=1, chan=2

Cach dung:
  python vietlott_535_to_pg.py --ky 00600 --dry-run
  python vietlott_535_to_pg.py --ky 00600
  python vietlott_535_to_pg.py --from 590 --to 600
  python vietlott_535_to_pg.py --latest
  python vietlott_535_to_pg.py --sync
  python vietlott_535_to_pg.py --html trang.html --dry-run   (trang luu tu trinh duyet)
"""

import argparse
import io
import os
import re
import sys
import time
import unicodedata
from datetime import datetime

import psycopg2
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

import pg_l535_to_gs

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
load_dotenv()

# ── Cau hinh DB ─────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "katalott"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "bin"),
}

# ── Trang ket qua ───────────────────────────────────────────────────────────
PAGE_URL = "https://vietlott.vn/vi/san-pham/lotto-5-35.html"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
DEBUG_FILE = "debug_535.html"

THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA})


# ── Helpers ───────────────────────────────────────────────────────────────────
def first_int(s: str) -> int:
    """Lay so dau tien: '7.483.495.000 CHUA DAT MUC CHIA' -> 7483495000."""
    m = re.search(r"\d[\d.,]*", s)
    return int(re.sub(r"\D", "", m.group(0))) if m else 0


def clean(tag) -> str:
    text = unicodedata.normalize("NFC", tag.get_text(" ", strip=True))
    return " ".join(text.split())


# ── Parse ─────────────────────────────────────────────────────────────────────
def parse_page(html: str, ky: str | None = None) -> dict:
    """
    Parse HTML trang san pham -> dict khop schema l535kq.
    Bao loi (ValueError) neu thieu du lieu, de khong ghi so sai vao DB.
    """
    soup = BeautifulSoup(html, "html.parser")

    # ── Ky quay va ngay ─────────────────────────────────────────────────────
    ky_tag = soup.select_one("[data-vl-per-ky]")
    day_tag = soup.select_one("[data-vl-per-day]")
    m_ky = re.search(r"\d{5}", clean(ky_tag)) if ky_tag else None
    m_day = re.search(r"\d{2}/\d{2}/\d{4}", clean(day_tag)) if day_tag else None
    if not m_ky or not m_day:
        raise ValueError("khong thay ky quay / ngay")

    page_ky = m_ky.group(0)
    if ky and page_ky != ky:
        raise ValueError(f"trang tra ve ky {page_ky}, khong phai {ky}")
    ngay = datetime.strptime(m_day.group(0), "%d/%m/%Y").date()

    # ── So quay: 5 so chinh + 1 so dac biet (cuoi) ──────────────────────────
    numbers = [
        s.get_text(strip=True).zfill(2)
        for s in soup.select('[data-vl-balls="lotto535"] span.mg-sp-ball')
        if s.get_text(strip=True).isdigit()
    ]
    if len(numbers) != 6:
        raise ValueError(f"can 6 so, doc duoc {len(numbers)}: {numbers}")

    data: dict = {
        "thu": THU_FROM_WEEKDAY[ngay.weekday()],
        "ngay": ngay,
        "dot": "1" if int(page_ky) % 2 == 1 else "2",
        "ky": page_ky,
    }
    for i, n in enumerate(numbers, start=1):
        data[f"n{i}"] = n

    # ── Bang giai thuong: Giai | Ket qua | So luong | Gia tri ───────────────
    # Cot dau gom ten giai + mo ta, vd "Giai nhat Trung 5 so chinh"
    prefixes = {
        "giải độc đắc": "dd",
        "giải nhất": "g1",
        "giải nhì": "g2",
        "giải ba": "g3",
        "giải tư": "g4",
        "giải năm": "g5",
        "giải khuyến khích": "kk",
    }
    for row in soup.select("table tr"):
        cols = row.find_all(["td", "th"])
        if len(cols) < 4:
            continue
        label = clean(cols[0]).lower()
        for name, prefix in prefixes.items():
            if label.startswith(name):
                data[f"{prefix}_cnt"] = first_int(clean(cols[2]))
                data[f"{prefix}_amt"] = first_int(clean(cols[3]))

    missing = [p for p in prefixes.values() if f"{p}_cnt" not in data]
    if missing:
        raise ValueError(f"thieu dong giai thuong: {missing}")

    # Ky chia: giai nhat > 10tr hoac giai nhi > 5tr -> dd_cnt = -1
    if data["g1_amt"] > 10_000_000 or data["g2_amt"] > 5_000_000:
        data["dd_cnt"] = -1

    return data


# ── Tai trang ────────────────────────────────────────────────────────────────
def fetch_ky(ky: str | None = None) -> dict | None:
    """ky=None -> ky moi nhat (trang khong co tham so drawCode)."""
    ky = ky.zfill(5) if ky else None
    label = ky or "moi nhat"
    params = {"drawCode": ky} if ky else None
    try:
        r = SESSION.get(PAGE_URL, params=params, timeout=20)
    except requests.RequestException as e:
        print(f"  [ERROR] Ky {label}: {e}")
        return None

    r.encoding = "utf-8"
    try:
        r.raise_for_status()
        return parse_page(r.text, ky)
    except (requests.HTTPError, ValueError) as e:
        with open(DEBUG_FILE, "w", encoding="utf-8") as f:
            f.write(r.text)
        print(f"  [ERROR] Ky {label}: HTTP {r.status_code} - {e}")
        print(f"  Da luu trang nhan duoc vao {DEBUG_FILE}")
        return None


# ── DB helpers ────────────────────────────────────────────────────────────────
def get_latest_ky_in_db(conn) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM public.l535kq;")
        row = cur.fetchone()
    return row[0] if row else 0


# ── Upsert ────────────────────────────────────────────────────────────────────
UPSERT_SQL = """
INSERT INTO public.l535kq (
    thu, ngay, dot, ky,
    n1, n2, n3, n4, n5, n6,
    dd_cnt, dd_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt, g4_cnt, g4_amt,
    g5_cnt, g5_amt, kk_cnt, kk_amt
) VALUES (
    %(thu)s, %(ngay)s, %(dot)s, %(ky)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s,
    %(dd_cnt)s, %(dd_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s, %(g4_cnt)s, %(g4_amt)s,
    %(g5_cnt)s, %(g5_amt)s, %(kk_cnt)s, %(kk_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay, dot=EXCLUDED.dot,
    n1=EXCLUDED.n1, n2=EXCLUDED.n2, n3=EXCLUDED.n3,
    n4=EXCLUDED.n4, n5=EXCLUDED.n5, n6=EXCLUDED.n6,
    dd_cnt=EXCLUDED.dd_cnt, dd_amt=EXCLUDED.dd_amt,
    g1_cnt=EXCLUDED.g1_cnt, g2_cnt=EXCLUDED.g2_cnt,
    g3_cnt=EXCLUDED.g3_cnt, g4_cnt=EXCLUDED.g4_cnt,
    g5_cnt=EXCLUDED.g5_cnt, kk_cnt=EXCLUDED.kk_cnt;
"""


def upsert(conn, data: dict):
    with conn.cursor() as cur:
        cur.execute(UPSERT_SQL, data)
    conn.commit()


def print_data(data: dict):
    print(
        f"  ky={data['ky']}  ngay={data['ngay']}  thu={data['thu']}  dot={data['dot']}"
    )
    print(
        f"  so : {data['n1']} {data['n2']} {data['n3']} {data['n4']} {data['n5']} | {data['n6']}"
    )
    print(
        f"  cnt: dd={data['dd_cnt']} g1={data['g1_cnt']} g2={data['g2_cnt']} "
        f"g3={data['g3_cnt']} g4={data['g4_cnt']} g5={data['g5_cnt']} kk={data['kk_cnt']}"
    )
    print(f"  dd_amt={data['dd_amt']:,}")


def save(conn, data: dict):
    print_data(data)
    if conn is None:
        print("  [DRY-RUN] Khong insert.")
    else:
        upsert(conn, data)
        print("  [OK] Upsert thanh cong.")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Scrape Vietlott Lotto 5/35 -> PostgreSQL"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 00600")
    grp.add_argument("--from", dest="ky_from", type=int, help="Ky bat dau")
    grp.add_argument("--latest", action="store_true", help="Lay & insert ky moi nhat")
    grp.add_argument(
        "--sync", action="store_true", help="Sync DB+1 -> Vietlott moi nhat"
    )
    grp.add_argument("--html", type=str, help="Doc tu file HTML da luu")
    parser.add_argument(
        "--to", dest="ky_to", type=int, help="Ky ket thuc (dung voi --from)"
    )
    parser.add_argument(
        "--delay", type=float, default=1.2, help="Delay giua cac ky (giay)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Chi in, khong insert DB"
    )
    args = parser.parse_args()

    if args.ky_from is not None and args.ky_to is None:
        parser.error("--from can dung voi --to")

    # --sync can doc DB de biet ky cuoi, ke ca khi dry-run
    conn = None
    if args.sync or not args.dry_run:
        conn = psycopg2.connect(**DB_CONFIG)
    out = None if args.dry_run else conn

    try:
        if args.html:
            with open(args.html, encoding="utf-8") as f:
                save(out, parse_page(f.read()))
            return

        if args.latest:
            data = fetch_ky()
            if data:
                save(out, data)
            return

        if args.sync:
            latest = fetch_ky()
            if not latest:
                return
            start = get_latest_ky_in_db(conn) + 1
            end = int(latest["ky"])
            if start > end:
                print("[INFO] DB da cap nhat day du.")
                return
        elif args.ky:
            start = end = int(args.ky)
        else:
            start, end = args.ky_from, args.ky_to

        for i in range(start, end + 1):
            ky = str(i).zfill(5)
            print(f"\n[KY {ky}]")
            data = fetch_ky(ky)
            if data is None:
                # Dung lai: tranh bo sot ky (sync dua vao MAX) va tranh goi don dap
                break
            save(out, data)
            if i < end:
                time.sleep(args.delay)
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    main()
    if "--dry-run" not in sys.argv:
        pg_l535_to_gs.main()
