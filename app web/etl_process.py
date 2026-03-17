# =============================================================================
# Desarrollado por: Ing. Kevin Fuel
# Archivo: etl_process.py
# Descripción: Pipeline ETL — Limpieza, validación y carga de datos crudos
#              (orders, customers, products) hacia una capa staging en SQLite.
# Motor destino compatible: SQLite (local) / PostgreSQL (producción)
# =============================================================================

import pandas as pd
import numpy as np
import sqlite3
import logging
import os
import sys
from datetime import datetime

# ---------------------------------------------------------------------------
# CONFIGURACIÓN DE LOGGING
# Se registra cada paso del proceso para auditoría y depuración.
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("etl_log.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# RUTAS DE ARCHIVOS — ajusta según tu entorno
# ---------------------------------------------------------------------------
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_DIR   = os.path.join(BASE_DIR, "data")
DB_PATH    = os.path.join(BASE_DIR, "roseamor.db")

ORDERS_CSV    = os.path.join(DATA_DIR, "orders.csv")
CUSTOMERS_CSV = os.path.join(DATA_DIR, "customers.csv")
PRODUCTS_CSV  = os.path.join(DATA_DIR, "products.csv")


# ===========================================================================
# BLOQUE 1 — EXTRACCIÓN (Extract)
# Leemos los 3 CSVs fuente tal como llegan (raw), sin transformar nada aún.
# dtype=str en order_id/customer_id/sku evita que pandas interprete IDs
# numéricos y pierda ceros a la izquierda (ej. C0001 → C1).
# ===========================================================================

def extract() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    logger.info("=== EXTRACCIÓN: leyendo archivos CSV fuente ===")

    orders = pd.read_csv(
        ORDERS_CSV,
        dtype={"order_id": str, "customer_id": str, "sku": str}
    )
    customers = pd.read_csv(
        CUSTOMERS_CSV,
        dtype={"customer_id": str}
    )
    products = pd.read_csv(
        PRODUCTS_CSV,
        dtype={"sku": str}
    )

    logger.info(f"  orders.csv    → {orders.shape[0]:,} filas, {orders.shape[1]} columnas")
    logger.info(f"  customers.csv → {customers.shape[0]:,} filas, {customers.shape[1]} columnas")
    logger.info(f"  products.csv  → {products.shape[0]:,} filas, {products.shape[1]} columnas")

    return orders, customers, products


# ===========================================================================
# BLOQUE 2 — TRANSFORMACIÓN DE ORDERS (Transform)
# Aplicamos todas las reglas de calidad de datos encontradas en el perfilado:
#   • 15 filas duplicadas (mismo order_id completo)
#   • 10 nulos en unit_price
#   • 8 cantidades negativas (posibles devoluciones sin marca)
#   • 6 fechas imposibles ("2025-13-40")
# ===========================================================================

def transform_orders(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("=== TRANSFORMACIÓN: orders ===")
    original_count = len(df)

    # ------------------------------------------------------------------
    # 2.1 Eliminar duplicados exactos
    # Se encontraron 15 filas con order_id duplicado y valores idénticos.
    # Se conserva la primera ocurrencia (keep='first') como registro válido.
    # ------------------------------------------------------------------
    df = df.drop_duplicates()
    removed_dups = original_count - len(df)
    logger.info(f"  [2.1] Duplicados eliminados: {removed_dups}")

    # ------------------------------------------------------------------
    # 2.2 Parsear fechas — errors='coerce' convierte valores imposibles
    # como "2025-13-40" en NaT en lugar de lanzar excepción.
    # Se encontraron 6 registros con esa fecha inválida.
    # ------------------------------------------------------------------
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    invalid_dates = df["order_date"].isnull().sum()
    logger.info(f"  [2.2] Fechas inválidas detectadas: {invalid_dates} → se eliminan")

    # Eliminamos las filas sin fecha válida porque no podemos imputar
    # una fecha de negocio de manera confiable sin información adicional.
    df = df.dropna(subset=["order_date"])

    # ------------------------------------------------------------------
    # 2.3 Eliminar nulos en unit_price
    # Se encontraron 10 registros sin precio. No es posible calcular
    # ingresos ni margen sin este dato → se descartan.
    # ------------------------------------------------------------------
    null_prices = df["unit_price"].isnull().sum()
    logger.info(f"  [2.3] Nulos en unit_price: {null_prices} → se eliminan")
    df = df.dropna(subset=["unit_price"])

    # ------------------------------------------------------------------
    # 2.4 Eliminar cantidades negativas
    # Se encontraron 8 pedidos con quantity < 0. Estos podrían representar
    # devoluciones, pero sin una columna tipo "order_type" no es posible
    # distinguirlos de errores de carga. Se excluyen del análisis de ventas.
    # ------------------------------------------------------------------
    neg_qty = (df["quantity"] <= 0).sum()
    logger.info(f"  [2.4] Cantidades negativas/cero: {neg_qty} → se eliminan")
    df = df[df["quantity"] > 0]

    # ------------------------------------------------------------------
    # 2.5 Eliminar precios negativos (control de sanidad)
    # En el perfilado no se encontraron, pero la regla se aplica como
    # salvaguarda para futuros archivos.
    # ------------------------------------------------------------------
    neg_price = (df["unit_price"] <= 0).sum()
    logger.info(f"  [2.5] Precios negativos/cero: {neg_price} → se eliminan")
    df = df[df["unit_price"] > 0]

    # ------------------------------------------------------------------
    # 2.6 Normalizar canal a minúsculas y strip de espacios
    # Garantiza consistencia en filtros y agrupaciones.
    # ------------------------------------------------------------------
    df["channel"] = df["channel"].str.strip().str.lower()

    # ------------------------------------------------------------------
    # 2.7 Columnas derivadas — calculadas una sola vez en el ETL
    # revenue  = ingresos brutos del pedido
    # year_month = clave de tiempo para granularidad mensual
    # ------------------------------------------------------------------
    df["revenue"]    = (df["quantity"] * df["unit_price"]).round(2)
    df["year_month"] = df["order_date"].dt.to_period("M").astype(str)

    logger.info(f"  Orders limpias: {len(df):,} (de {original_count:,} originales)")
    return df.reset_index(drop=True)


# ===========================================================================
# BLOQUE 3 — TRANSFORMACIÓN DE CUSTOMERS
# Problemas encontrados:
#   • 5 nulos en 'country'
#   • 5 nulos en 'segment'
#   • Sin duplicados
# ===========================================================================

def transform_customers(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("=== TRANSFORMACIÓN: customers ===")

    # ------------------------------------------------------------------
    # 3.1 Imputar nulos en country y segment con "Unknown"
    # Se prefiere imputar (no eliminar) porque el cliente puede tener
    # pedidos válidos; perder el registro rompería integridad referencial.
    # ------------------------------------------------------------------
    null_country = df["country"].isnull().sum()
    null_segment = df["segment"].isnull().sum()
    df["country"]  = df["country"].fillna("Unknown")
    df["segment"]  = df["segment"].fillna("Unknown")
    logger.info(f"  [3.1] Nulos country: {null_country}, segment: {null_segment} → imputados como 'Unknown'")

    # ------------------------------------------------------------------
    # 3.2 Normalizar texto: strip y title-case para consistencia visual
    # ------------------------------------------------------------------
    df["name"]    = df["name"].str.strip()
    df["country"] = df["country"].str.strip().str.title()
    df["segment"] = df["segment"].str.strip().str.title()

    # ------------------------------------------------------------------
    # 3.3 Parsear created_at como fecha
    # ------------------------------------------------------------------
    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")

    logger.info(f"  Customers limpios: {len(df):,}")
    return df.reset_index(drop=True)


# ===========================================================================
# BLOQUE 4 — TRANSFORMACIÓN DE PRODUCTS
# Problemas encontrados:
#   • 2 nulos en 'category' (SKU0036, SKU0039)
#   • SKU0036 tiene cost = -6.94 (costo negativo — error de carga)
#   • 11 productos inactivos (active=False) — se mantienen para historial
# ===========================================================================

def transform_products(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("=== TRANSFORMACIÓN: products ===")

    # ------------------------------------------------------------------
    # 4.1 Imputar categorías nulas como "Uncategorized"
    # Se mantienen los SKUs porque ya tienen pedidos asociados.
    # ------------------------------------------------------------------
    null_cat = df["category"].isnull().sum()
    df["category"] = df["category"].fillna("Uncategorized")
    logger.info(f"  [4.1] Nulos en category: {null_cat} → imputados como 'Uncategorized'")

    # ------------------------------------------------------------------
    # 4.2 Corregir costos negativos
    # Se encontró 1 SKU con cost = -6.94. Se toma el valor absoluto
    # porque es casi seguro un error de signo en la digitación.
    # ------------------------------------------------------------------
    neg_cost = (df["cost"] < 0).sum()
    df["cost"] = df["cost"].abs()
    logger.info(f"  [4.2] Costos negativos corregidos: {neg_cost} (valor absoluto)")

    # ------------------------------------------------------------------
    # 4.3 Normalizar active como booleano Python
    # ------------------------------------------------------------------
    df["active"] = df["active"].astype(str).str.strip().str.title().map(
        {"True": True, "False": False}
    ).fillna(False)

    logger.info(f"  Productos limpios: {len(df):,} (activos: {df['active'].sum()}, inactivos: {(~df['active']).sum()})")
    return df.reset_index(drop=True)


# ===========================================================================
# BLOQUE 5 — CARGA (Load) en SQLite
# Crea o reemplaza las tablas staging en la base de datos local.
# En producción, conn se reemplaza por psycopg2 / SQLAlchemy + PostgreSQL.
# ===========================================================================

def load_to_db(orders: pd.DataFrame, customers: pd.DataFrame, products: pd.DataFrame):
    logger.info("=== CARGA: escribiendo tablas en SQLite ===")

    conn = sqlite3.connect(DB_PATH)

    # if_exists='replace' trunca y recarga — apropiado para full refresh.
    # Para cargas incrementales cambiar a 'append' + lógica de upsert.
    orders.to_sql("stg_orders",    conn, if_exists="replace", index=False)
    customers.to_sql("stg_customers", conn, if_exists="replace", index=False)
    products.to_sql("stg_products",  conn, if_exists="replace", index=False)

    # ------------------------------------------------------------------
    # Crear vista analítica desnormalizada (fact + dims)
    # Útil para la app Streamlit y consultas ad-hoc directas.
    # ------------------------------------------------------------------
    conn.execute("DROP VIEW IF EXISTS vw_sales_detail")
    conn.execute("""
        CREATE VIEW vw_sales_detail AS
        SELECT
            o.order_id,
            o.order_date,
            o.year_month,
            o.channel,
            o.customer_id,
            c.name          AS customer_name,
            c.country,
            c.segment,
            o.sku,
            p.category,
            p.cost          AS unit_cost,
            p.active        AS product_active,
            o.quantity,
            o.unit_price,
            o.revenue,
            ROUND(o.quantity * p.cost, 2)          AS total_cost,
            ROUND(o.revenue - o.quantity * p.cost, 2) AS margin
        FROM stg_orders o
        LEFT JOIN stg_customers c ON o.customer_id = c.customer_id
        LEFT JOIN stg_products  p ON o.sku = p.sku
    """)
    conn.commit()

    # Verificación rápida de carga
    counts = {
        tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        for tbl in ["stg_orders", "stg_customers", "stg_products"]
    }
    conn.close()

    logger.info(f"  stg_orders    → {counts['stg_orders']:,} filas cargadas")
    logger.info(f"  stg_customers → {counts['stg_customers']:,} filas cargadas")
    logger.info(f"  stg_products  → {counts['stg_products']:,} filas cargadas")
    logger.info(f"  Vista vw_sales_detail creada ✓")
    logger.info(f"  Base de datos: {DB_PATH}")


# ===========================================================================
# BLOQUE 6 — REPORTE DE CALIDAD POST-CARGA
# Imprime un resumen de KPIs para confirmar que el pipeline fue exitoso.
# ===========================================================================

def quality_report(orders: pd.DataFrame, products: pd.DataFrame):
    logger.info("=== REPORTE DE CALIDAD POST-ETL ===")

    orders_m = orders.merge(products[["sku","cost"]], on="sku", how="left")
    orders_m["total_cost"] = orders_m["quantity"] * orders_m["cost"]
    orders_m["margin"]     = orders_m["revenue"] - orders_m["total_cost"]

    total_revenue = orders_m["revenue"].sum()
    total_margin  = orders_m["margin"].sum()
    n_orders      = len(orders_m)
    avg_ticket    = total_revenue / n_orders if n_orders > 0 else 0

    logger.info(f"  Pedidos limpios  : {n_orders:,}")
    logger.info(f"  Ventas totales   : ${total_revenue:>14,.2f}")
    logger.info(f"  Margen total     : ${total_margin:>14,.2f}")
    logger.info(f"  Margen %         : {total_margin/total_revenue*100:.1f}%")
    logger.info(f"  Ticket promedio  : ${avg_ticket:>14,.2f}")


# ===========================================================================
# PUNTO DE ENTRADA PRINCIPAL
# ===========================================================================

def main():
    logger.info("=" * 60)
    logger.info("  INICIO ETL — RoseAmor BI Pipeline")
    logger.info(f"  Fecha de ejecución: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    # Verificar que existen los CSVs
    for path in [ORDERS_CSV, CUSTOMERS_CSV, PRODUCTS_CSV]:
        if not os.path.exists(path):
            logger.error(f"Archivo no encontrado: {path}")
            sys.exit(1)

    # Pipeline
    orders_raw, customers_raw, products_raw = extract()

    orders_clean    = transform_orders(orders_raw)
    customers_clean = transform_customers(customers_raw)
    products_clean  = transform_products(products_raw)

    load_to_db(orders_clean, customers_clean, products_clean)
    quality_report(orders_clean, products_clean)

    logger.info("=" * 60)
    logger.info("  ETL COMPLETADO EXITOSAMENTE ✓")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
