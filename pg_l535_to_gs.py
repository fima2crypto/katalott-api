import gspread
import pandas as pd
from sqlalchemy import create_engine
from google.oauth2.service_account import Credentials

from core.database import DB_CONFIG

##l535
##SPREADSHEET_ID = "1ZhastXK39USI6bSxjl7brM_8sYRjmLUXUSt8ZL2RFEQ"

SPREADSHEET_ID = "1ZhastXK39USI6bSxjl7brM_8sYRjmLUXUSt8ZL2RFEQ"
WORKSHEET_NAME = "KQ535"
CREDENTIALS_FILE = "credentials.json"


# ======================
# CONNECT SHEET
# ======================
def connect_gsheet():
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
    client = gspread.authorize(creds)

    sheet = client.open_by_key(SPREADSHEET_ID)
    worksheet = sheet.worksheet(WORKSHEET_NAME)
    return worksheet


# ======================
# GET MAX KY IN SHEET
# ======================
def get_max_ky(worksheet):
    data = worksheet.get_all_records()

    if not data:
        return None

    df = pd.DataFrame(data)

    col = "ky" if "ky" in df.columns else "KY" if "KY" in df.columns else None
    if not col:
        return None

    print(str(df[col].max()).strip())
    return str(df[col].max()).strip()


# ======================
# FETCH NEW DATA
# ======================
def fetch_new_data(max_ky):
    # Build connection string từ DB_CONFIG có sẵn, không cần sửa core/database.py
    db = DB_CONFIG
    engine = create_engine(
        f"postgresql+psycopg2://{db['user']}:{db['password']}@{db['host']}:{db.get('port', 5432)}/{db['dbname']}"
    )

    columns = """
        thu, ngay, dot, ky, 
        n1,n2,n3,n4,n5,n6,
        dd_amt,
        dd_cnt,
        g1_cnt,
        g2_cnt,
        g3_cnt,
        g4_cnt,    
        g5_cnt,
        kk_cnt
    """

    if max_ky:
        query = f"""
            SELECT {columns} FROM l535kq WHERE ky > '{max_ky}' ORDER BY TRIM(ky) DESC
        """
    else:
        query = f"""
            SELECT {columns}
            FROM l535kq
            ORDER BY TRIM(ky) ASC
        """


    df = pd.read_sql(query, engine)

    # ==========================
    # TRANSFORM: ngay yyyy-mm-dd → dd/mm/yyyy
    # ==========================
    if "ngay" in df.columns:
        df["ngay"] = pd.to_datetime(df["ngay"], errors="coerce").dt.strftime("%d/%m/%Y")

    # ==========================
    # TRANSFORM: ky → 5 ký tự, pad số 0 ở đầu (vd: 6501 → 06501)
    # ==========================
    if "ky" in df.columns:
        df["ky"] = df["ky"].astype(str).str.strip().str.zfill(5)

    #cols_n_update = ['n1', 'n2', 'n3','n4','n5','n6']    
    #for col in cols_n_update:
        # Chuyển sang string, xóa số 0 ở đầu, nếu rỗng thì trả về '0'
        #df[col] = df[col].astype(str).str.lstrip('0')
     #   df[col] = df[col].astype(int) 

    return df


# ======================
# APPEND TO SHEET
# ======================
def append_to_sheet(df, worksheet):
    if df.empty:
        print("No new data.")
        return

    # 🔥 sort DESC (cao → thấp)
    df = df.sort_values(by="ky", ascending=False)

    # 🔥 fix date + null + json
    #df = df.fillna("").astype(str)
   # df = df.fillna("")

    rows = df.values.tolist()
   
    worksheet.insert_rows(rows, row=2, value_input_option="USER_ENTERED")

    print(f"Inserted {len(rows)} rows.")


# ======================
# MAIN
# ======================
def main():
    worksheet = connect_gsheet()

    ##max_ky = get_max_ky(worksheet)
    max_ky = worksheet.acell("D2").value
    print("Max KY in sheet:", max_ky)

    df = fetch_new_data(max_ky)
    print("New rows:", len(df))

    append_to_sheet(df, worksheet)


if __name__ == "__main__":
    main()
    