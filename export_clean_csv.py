# =============================================================================
# Desarrollado por: Ing. Kevin Fuel
# Archivo: export_clean_csv.py
# Descripción: Exporta las tablas limpias de roseamor.db a CSV
#              para conectar directamente desde Power BI Desktop.
# Uso: python export_clean_csv.py
# =============================================================================

import sqlite3
import pandas as pd
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH  = os.path.join(BASE_DIR, "roseamor.db")
DATA_DIR = os.path.join(BASE_DIR, "data")

def main():
    if not os.path.exists(DB_PATH):
        print("❌ No se encontró roseamor.db — ejecuta primero: python etl_process.py")
        return

    conn = sqlite3.connect(DB_PATH)

    exports = {
        "clean_orders.csv":    "SELECT * FROM stg_orders",
        "clean_customers.csv": "SELECT * FROM stg_customers",
        "clean_products.csv":  "SELECT * FROM stg_products",
        "clean_sales_detail.csv": "SELECT * FROM vw_sales_detail",
    }

    for filename, query in exports.items():
        df = pd.read_sql_query(query, conn)
        path = os.path.join(DATA_DIR, filename)
        df.to_csv(path, index=False, encoding="utf-8-sig")  # utf-8-sig para Excel/Power BI
        print(f"  ✅ {filename} → {len(df):,} filas exportadas")

    conn.close()
    print(f"\n📁 Archivos guardados en: {DATA_DIR}")
    print("➡️  Ahora importa estos CSV desde Power BI Desktop: Obtener datos → Texto/CSV")

if __name__ == "__main__":
    main()
