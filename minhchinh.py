"""
Crawl dữ liệu kết quả xổ số điện toán KENO từ minhchinh.com
URL: https://www.minhchinh.com/xo-so-dien-toan-keno.html

Chỉ lấy: Kỳ, Ngày, Giờ, và 20 số kết quả (không lấy thống kê Tài/Xỉu, Chẵn/Lẻ).

Cách hoạt động:
- Tải HTML của trang bằng requests
- Lấy toàn bộ text hiển thị bằng BeautifulSoup
- Dùng regex để tách từng kỳ quay số theo mẫu:
    #<mã kỳ>
    <ngày dd/mm/yyyy>
    <giờ hh:mm>
    <20 số 2 chữ số>

Lưu ý: trang chỉ hiển thị ~15 kỳ mới nhất trên trang chính (có phân trang
bằng JavaScript "chosePage(2)" gọi AJAX nội bộ, không phải link tĩnh),
nên script này lấy được dữ liệu của trang hiện tại (page 1).
"""

import re
import json
import csv
import requests
from bs4 import BeautifulSoup

URL = "https://www.minhchinh.com/xo-so-dien-toan-keno.html"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}

# Mẫu regex khớp với cấu trúc mỗi kỳ Keno trên trang: kỳ, ngày, giờ, 20 số
PATTERN = re.compile(
    r"#(?P<ky>\d+)\s*"
    r"(?P<ngay>\d{2}/\d{2}/\d{4})\s*"
    r"(?P<gio>\d{2}:\d{2})\s*"
    r"(?P<so>(?:\d{2}\s+){19}\d{2})"
)


def fetch_html(url: str = URL) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


def extract_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    # Loại bỏ script/style để tránh nhiễu regex
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.get_text(separator="\n")


def parse_keno(text: str):
    results = []
    for m in PATTERN.finditer(text):
        numbers = m.group("so").split()
        results.append(
            {
                "ky": m.group("ky"),
                "ngay": m.group("ngay"),
                "gio": m.group("gio"),
                "so": numbers,          # danh sách 20 số
            }
        )
    return results


def save_csv(data, path="keno_results.csv"):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["Ky", "Ngay", "Gio"] + [f"So{i+1}" for i in range(20)]
        )
        for row in data:
            writer.writerow(
                [row["ky"], row["ngay"], row["gio"]] + row["so"]
            )


def save_json(data, path="keno_results.json"):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def main():
    html = fetch_html()
    text = extract_text(html)
    data = parse_keno(text)

    if not data:
        print("Không tìm thấy dữ liệu — có thể cấu trúc trang đã thay đổi.")87
        return

    print(f"Đã lấy được {len(data)} kỳ Keno.\n")
    for row in data:
        print(
            f"Kỳ #{row['ky']} | {row['ngay']} {row['gio']} | "
            f"Số: {' '.join(row['so'])}"
        )

    save_csv(data)
    save_json(data)
    print("\nĐã lưu file: keno_results.csv và keno_results.json")


if __name__ == "__main__":
    main()