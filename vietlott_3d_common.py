"""Phan dung chung cho vietlott_3dc_to_pg.py va vietlott_3dp_to_pg.py."""

import argparse
import os
import re
import time
from datetime import datetime

import psycopg2
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "katalott"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "bin"),
}

THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def parse_int(tag) -> int:
    text = re.sub(r"\D", "", tag.get_text()) if tag else ""
    if not text:
        raise ValueError("thieu so luong / gia tri giai")
    return int(text)


def triples(tag, group: str, ball: str, expected: int) -> str:
    """Ghep cac bo ba so trong tag thanh chuoi '590 029 ...'."""
    nums = [
        "".join(b.get_text(strip=True) for b in g.select(ball))
        for g in tag.select(group)
    ]
    if len(nums) != expected or not all(re.fullmatch(r"\d{3}", n) for n in nums):
        raise ValueError(f"can {expected} bo ba so, doc duoc {nums}")
    return " ".join(nums)


def parse_page(html: str, pane_id: str, ky: str | None = None) -> dict:
    """pane_id: 'm3Plus' (Max 3D+) hoac 'm3Pro' (Max 3D Pro)."""
    soup = BeautifulSoup(html, "html.parser")

    ky_tag = soup.select_one("[data-vl-per-ky]")
    day_tag = soup.select_one("[data-vl-per-day]")
    m_ky = re.search(r"\d{5}", ky_tag.get_text()) if ky_tag else None
    m_day = re.search(r"\d{2}/\d{2}/\d{4}", day_tag.get_text()) if day_tag else None
    if not m_ky or not m_day:
        raise ValueError("khong thay ky quay / ngay")
    page_ky = m_ky.group(0)
    if ky and page_ky != ky:
        raise ValueError(f"trang tra ve ky {page_ky}, khong phai {ky}")
    ngay = datetime.strptime(m_day.group(0), "%d/%m/%Y").date()

    pane = soup.select_one(f"#{pane_id}")
    if pane is None:
        raise ValueError(f"khong thay khoi #{pane_id}")

    data: dict = {"thu": THU_FROM_WEEKDAY[ngay.weekday()], "ngay": ngay, "ky": page_ky}

    # Giai dac biet (va giai phu dac biet voi 3D Pro)
    if pane_id == "m3Pro":
        first = pane.select_one(".m3p-jp__res")
        amounts = pane.select(".m3p-jp__amt")
        names = ["db", "gp"]
    else:
        first = pane.select_one(".m3-res__row")
        amounts = pane.select(".m3-db")
        names = ["db"]
    if first is None or len(amounts) != len(names):
        raise ValueError("khong thay giai dac biet")
    data["db"] = triples(first, ".m3-tri", "span", 2)
    for name, box in zip(names, amounts):
        data[f"{name}_amt"] = parse_int(box.select_one("strong:not([data-vl-prize])"))
        data[f"{name}_cnt"] = parse_int(box.select_one("strong[data-vl-prize]"))

    # Giai nhat -> giai sau
    rows = pane.select("ol.m3-prize > li")
    if len(rows) != 6:
        raise ValueError(f"can 6 hang giai, doc duoc {len(rows)}")
    for i, row in enumerate(rows, start=1):
        data[f"g{i}_amt"] = parse_int(row.select_one(".m3-prize__name strong"))
        data[f"g{i}_cnt"] = parse_int(row.select_one("b[data-vl-prize]"))
    for i, expected in ((1, 4), (2, 6), (3, 8)):
        data[f"g{i}"] = triples(rows[i - 1], ".m3-tb", ".m3-sb", expected)

    return data


def print_data(data: dict):
    print(f"  ky={data['ky']}  ngay={data['ngay']}  thu={data['thu']}")
    for k in ("db", "g1", "g2", "g3"):
        print(f"  {k} = {data[k]}")
    keys = [k for k in ("db", "gp", "g1", "g2", "g3", "g4", "g5", "g6") if f"{k}_cnt" in data]
    print("  cnt: " + " ".join(f"{k}={data[k + '_cnt']}" for k in keys))


def run(title: str, page_url: str, pane_id: str, table: str, upsert_sql: str, debug_file: str):
    parser = argparse.ArgumentParser(description=f"Scrape Vietlott {title} -> PostgreSQL")
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 00823")
    grp.add_argument("--from", dest="ky_from", type=int, help="Ky bat dau")
    grp.add_argument("--latest", action="store_true", help="Lay & insert ky moi nhat")
    grp.add_argument("--sync", action="store_true", help="Sync DB+1 -> Vietlott moi nhat")
    grp.add_argument("--html", type=str, help="Doc tu file HTML da luu")
    parser.add_argument("--to", dest="ky_to", type=int, help="Ky ket thuc (dung voi --from)")
    parser.add_argument("--delay", type=float, default=1.2, help="Delay giua cac ky (giay)")
    parser.add_argument("--dry-run", action="store_true", help="Chi in, khong insert DB")
    args = parser.parse_args()

    if args.ky_from is not None and args.ky_to is None:
        parser.error("--from can dung voi --to")

    # --sync can doc DB de biet ky cuoi, ke ca khi dry-run
    conn = None
    if args.sync or not args.dry_run:
        conn = psycopg2.connect(**DB_CONFIG)

    def fetch(ky: str | None = None) -> dict | None:
        label = ky or "moi nhat"
        try:
            r = SESSION.get(page_url, params={"drawCode": ky} if ky else None, timeout=20)
        except requests.RequestException as e:
            print(f"  [ERROR] Ky {label}: {e}")
            return None
        r.encoding = "utf-8"
        try:
            r.raise_for_status()
            return parse_page(r.text, pane_id, ky)
        except (requests.HTTPError, ValueError) as e:
            with open(debug_file, "w", encoding="utf-8") as f:
                f.write(r.text)
            print(f"  [ERROR] Ky {label}: HTTP {r.status_code} - {e}")
            print(f"  Da luu trang nhan duoc vao {debug_file}")
            return None

    def save(data: dict):
        print_data(data)
        if args.dry_run:
            print("  [DRY-RUN] Khong insert.")
            return
        with conn.cursor() as cur:
            cur.execute(upsert_sql, data)
        conn.commit()
        print("  [OK] Upsert thanh cong.")

    try:
        if args.html:
            with open(args.html, encoding="utf-8") as f:
                save(parse_page(f.read(), pane_id))
            return

        if args.latest:
            data = fetch()
            if data:
                save(data)
            return

        if args.sync:
            latest = fetch()
            if not latest:
                return
            with conn.cursor() as cur:
                cur.execute(f"SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM {table};")
                start = cur.fetchone()[0] + 1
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
            data = fetch(ky)
            if data is None:
                # Dung lai: tranh bo sot ky (sync dua vao MAX) va tranh goi don dap
                break
            save(data)
            if i < end:
                time.sleep(args.delay)
    finally:
        if conn:
            conn.close()
