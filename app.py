# =============================================================================
# Desarrollado por: Ing. Kevin Fuel
# Archivo: app.py
# Descripción: Aplicación web con Streamlit para registrar nuevos pedidos.
#              Base de datos: SQLite local (roseamor.db)
#              Ejecución: streamlit run app.py
# =============================================================================

import streamlit as st
import sqlite3
import pandas as pd
import os
import re
from datetime import date, datetime

# ---------------------------------------------------------------------------
# CONFIGURACIÓN GENERAL DE LA PÁGINA
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="RoseAmor — Registro de Pedidos",
    page_icon="🌹",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Ruta de la base de datos (misma carpeta que este script)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roseamor.db")

# Canales válidos según los datos originales
VALID_CHANNELS = ["ecommerce", "wholesale", "retail", "export"]


# ===========================================================================
# BLOQUE 1: INICIALIZACIÓN DE BASE DE DATOS
# Crea la tabla de pedidos si no existe, evitando errores en primera ejecución.
# ===========================================================================

def init_db():
    """Crea la base de datos y la tabla de pedidos si no existen."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS stg_orders (
            order_id     TEXT PRIMARY KEY,
            customer_id  TEXT NOT NULL,
            sku          TEXT NOT NULL,
            quantity     INTEGER NOT NULL,
            unit_price   REAL NOT NULL,
            order_date   TEXT NOT NULL,
            channel      TEXT NOT NULL,
            revenue      REAL GENERATED ALWAYS AS
                         (ROUND(quantity * unit_price, 2)) VIRTUAL,
            created_at   TEXT DEFAULT (datetime('now'))
        )
    """)

    # Tabla de log de auditoría — registra quién ingresó cada pedido y cuándo
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            action      TEXT NOT NULL,
            order_id    TEXT NOT NULL,
            timestamp   TEXT DEFAULT (datetime('now')),
            detail      TEXT
        )
    """)
    conn.commit()
    conn.close()


# ===========================================================================
# BLOQUE 2: FUNCIONES DE ACCESO A DATOS
# ===========================================================================

def insert_order(order: dict) -> tuple[bool, str]:
    """
    Inserta un nuevo pedido en stg_orders.
    Retorna (True, mensaje_ok) o (False, mensaje_error).
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("""
            INSERT INTO stg_orders
                (order_id, customer_id, sku, quantity, unit_price, order_date, channel)
            VALUES
                (:order_id, :customer_id, :sku, :quantity, :unit_price, :order_date, :channel)
        """, order)

        # Registro de auditoría
        conn.execute("""
            INSERT INTO audit_log (action, order_id, detail)
            VALUES ('INSERT', ?, ?)
        """, (order["order_id"], f"revenue={order['quantity']*order['unit_price']:.2f}"))

        conn.commit()
        return True, f"✅ Pedido **{order['order_id']}** registrado exitosamente."
    except sqlite3.IntegrityError:
        return False, f"❌ El `order_id` **{order['order_id']}** ya existe en la base de datos."
    except Exception as e:
        return False, f"❌ Error al guardar: {str(e)}"
    finally:
        conn.close()


def get_recent_orders(limit: int = 50) -> pd.DataFrame:
    """Retorna los últimos N pedidos registrados."""
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(f"""
        SELECT order_id, customer_id, sku, quantity, unit_price,
               ROUND(quantity * unit_price, 2) AS revenue,
               order_date, channel, created_at
        FROM stg_orders
        ORDER BY created_at DESC
        LIMIT {limit}
    """, conn)
    conn.close()
    return df


def get_kpi_summary() -> dict:
    """Calcula KPIs básicos de los pedidos en la base de datos."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT
            COUNT(*)                                AS n_orders,
            ROUND(SUM(quantity * unit_price), 2)   AS total_revenue,
            ROUND(AVG(quantity * unit_price), 2)   AS avg_ticket
        FROM stg_orders
    """).fetchone()
    conn.close()
    return {"n_orders": row[0], "total_revenue": row[1] or 0, "avg_ticket": row[2] or 0}


def order_id_exists(order_id: str) -> bool:
    """Verifica si un order_id ya existe en la tabla."""
    conn = sqlite3.connect(DB_PATH)
    count = conn.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE order_id = ?", (order_id,)
    ).fetchone()[0]
    conn.close()
    return count > 0


# ===========================================================================
# BLOQUE 3: VALIDACIONES DEL FORMULARIO
# Todas las validaciones se ejecutan antes de intentar el INSERT.
# ===========================================================================

def validate_order(data: dict) -> list[str]:
    """
    Valida los campos del formulario.
    Retorna lista de errores (vacía si todo es válido).
    """
    errors = []

    # 3.1 Campos obligatorios no vacíos
    required = ["order_id", "customer_id", "sku", "channel"]
    for field in required:
        if not data.get(field, "").strip():
            errors.append(f"El campo **{field}** es obligatorio.")

    # 3.2 Formato order_id: debe coincidir con patrón O + 6 dígitos
    if data.get("order_id") and not re.match(r"^O\d{6}$", data["order_id"].strip()):
        errors.append("**order_id** debe tener formato `O` seguido de 6 dígitos (ej. O001500).")

    # 3.3 Formato customer_id: C + 4 dígitos
    if data.get("customer_id") and not re.match(r"^C\d{4}$", data["customer_id"].strip()):
        errors.append("**customer_id** debe tener formato `C` seguido de 4 dígitos (ej. C0001).")

    # 3.4 Formato SKU: SKU + 4 dígitos
    if data.get("sku") and not re.match(r"^SKU\d{4}$", data["sku"].strip().upper()):
        errors.append("**sku** debe tener formato `SKU` seguido de 4 dígitos (ej. SKU0001).")

    # 3.5 Cantidad: entero positivo
    if data.get("quantity") is not None and data["quantity"] <= 0:
        errors.append("**quantity** debe ser mayor que 0.")

    # 3.6 Precio unitario: positivo
    if data.get("unit_price") is not None and data["unit_price"] <= 0:
        errors.append("**unit_price** debe ser mayor que 0.")

    # 3.7 Fecha no puede ser futura más de 1 día (margen de zona horaria)
    if data.get("order_date"):
        try:
            order_dt = datetime.strptime(str(data["order_date"]), "%Y-%m-%d").date()
            if order_dt > date.today():
                errors.append("**order_date** no puede ser una fecha futura.")
        except ValueError:
            errors.append("**order_date** tiene un formato inválido (use YYYY-MM-DD).")

    # 3.8 Canal debe ser uno de los valores permitidos
    if data.get("channel") and data["channel"] not in VALID_CHANNELS:
        errors.append(f"**channel** debe ser uno de: {', '.join(VALID_CHANNELS)}.")

    # 3.9 Verificar duplicado de order_id en tiempo real
    if data.get("order_id") and order_id_exists(data["order_id"].strip()):
        errors.append(f"El **order_id** `{data['order_id']}` ya existe. Use un ID único.")

    return errors


# ===========================================================================
# BLOQUE 4: INTERFAZ DE USUARIO — Streamlit
# ===========================================================================

def render_header():
    col1, col2 = st.columns([1, 4])
    with col1:
        st.markdown("# 🌹")
    with col2:
        st.title("RoseAmor — Registro de Pedidos")
        st.caption("Sistema de ingreso de órdenes de venta | Desarrollado por: Ing. Kevin Fuel")
    st.divider()


def render_kpis():
    """Mini-dashboard de KPIs en tiempo real."""
    kpis = get_kpi_summary()
    c1, c2, c3 = st.columns(3)
    c1.metric("📦 Pedidos registrados", f"{kpis['n_orders']:,}")
    c2.metric("💰 Ventas totales",      f"${kpis['total_revenue']:,.2f}")
    c3.metric("🎟 Ticket promedio",     f"${kpis['avg_ticket']:,.2f}")


def render_form():
    """Formulario de ingreso de nuevos pedidos."""
    st.subheader("➕ Nuevo Pedido")

    with st.form("order_form", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)

        with col1:
            order_id    = st.text_input("Order ID *",    placeholder="O001500",
                                         help="Formato: O + 6 dígitos")
            customer_id = st.text_input("Customer ID *", placeholder="C0001",
                                         help="Formato: C + 4 dígitos")
            sku         = st.text_input("SKU *",         placeholder="SKU0001",
                                         help="Formato: SKU + 4 dígitos")

        with col2:
            quantity    = st.number_input("Quantity *",   min_value=1,  value=1,  step=1)
            unit_price  = st.number_input("Unit Price *", min_value=0.01, value=10.00,
                                           step=0.01, format="%.2f")
            revenue_preview = quantity * unit_price
            st.metric("Revenue estimado", f"${revenue_preview:,.2f}")

        with col3:
            order_date  = st.date_input("Order Date *", value=date.today(),
                                         max_value=date.today())
            channel     = st.selectbox("Channel *", options=VALID_CHANNELS,
                                        index=0)
            st.markdown("&nbsp;")

        submitted = st.form_submit_button("💾 Registrar Pedido", use_container_width=True,
                                           type="primary")

    if submitted:
        # Construir diccionario de datos
        order_data = {
            "order_id":    order_id.strip().upper(),
            "customer_id": customer_id.strip().upper(),
            "sku":         sku.strip().upper(),
            "quantity":    int(quantity),
            "unit_price":  float(unit_price),
            "order_date":  str(order_date),
            "channel":     channel
        }

        # Validar antes de insertar
        errors = validate_order(order_data)

        if errors:
            st.error("**Por favor corrija los siguientes errores:**")
            for err in errors:
                st.markdown(f"- {err}")
        else:
            success, message = insert_order(order_data)
            if success:
                st.success(message)
                st.balloons()
            else:
                st.error(message)


def render_recent_orders():
    """Tabla con los últimos pedidos registrados."""
    st.subheader("📋 Últimos 50 Pedidos Registrados")

    df = get_recent_orders(50)

    if df.empty:
        st.info("Aún no hay pedidos registrados. Ingresa el primero con el formulario de arriba.")
        return

    # Formato visual
    df["unit_price"] = df["unit_price"].map("${:,.2f}".format)
    df["revenue"]    = df["revenue"].map("${:,.2f}".format)
    df.columns       = ["Order ID", "Customer ID", "SKU", "Qty",
                         "Unit Price", "Revenue", "Date", "Channel", "Registered At"]

    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption(f"Base de datos: `{DB_PATH}`")


def render_sidebar():
    with st.sidebar:
        st.image("https://img.icons8.com/color/96/rose.png", width=80)
        st.markdown("## RoseAmor BI")
        st.markdown("**Desarrollado por:**  \nIng. Kevin Fuel")
        st.divider()
        st.markdown("### ℹ️ Acerca de")
        st.markdown("""
        Esta aplicación permite registrar pedidos de ventas
        directamente en la base de datos local SQLite.

        **Canales disponibles:**
        - 🛒 ecommerce
        - 🏭 wholesale
        - 🏪 retail
        - 🌍 export
        """)
        st.divider()
        st.markdown(f"📁 **DB:** `roseamor.db`")
        st.markdown(f"🕐 `{datetime.now().strftime('%Y-%m-%d %H:%M')}`")

        if st.button("🔄 Refrescar datos"):
            st.rerun()


# ===========================================================================
# PUNTO DE ENTRADA PRINCIPAL
# ===========================================================================

def main():
    init_db()
    render_sidebar()
    render_header()
    render_kpis()
    st.divider()
    render_form()
    st.divider()
    render_recent_orders()


if __name__ == "__main__":
    main()
