"""
FastAPI - Vietlott Power 655 Analytics API
==========================================
Cài đặt: pip install fastapi uvicorn psycopg2-binary
Chạy   : uvicorn main:app --reload --port 8000
"""

import psycopg2  # type: ignore
import psycopg2.extras # type: ignore

# ══════════════════════════════════════════════════════════════
#  CẤU HÌNH DB
# ══════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "katalott",
    "user": "postgres",
    "password": "bin",
}


def get_db():
    try:
        conn = psycopg2.connect(**DB_CONFIG, connect_timeout=3)
        return conn
    except Exception as e:
        print(f"❌ LỖI KẾT NỐI DB: {e}")
        raise e  # Ném lỗi ra để FastAPI biết và dừng lại
