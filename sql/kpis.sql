-- =============================================================================
-- Desarrollado por: Ing. Kevin Fuel
-- Archivo: kpis.sql
-- Motor: PostgreSQL (compatible con SQLite con mínimos ajustes)
-- Descripción: Consultas SQL para cálculo de KPIs de negocio sobre el
--              modelo de datos staging de RoseAmor.
-- Tablas requeridas: stg_orders, stg_customers, stg_products
-- =============================================================================


-- ===========================================================================
-- SECCIÓN 0: VISTA BASE (ejecutar una vez si no existe el ETL)
-- Desnormaliza las 3 tablas en una sola capa de consumo.
-- ===========================================================================

CREATE OR REPLACE VIEW vw_sales_detail AS
SELECT
    o.order_id,
    o.order_date,
    DATE_TRUNC('month', o.order_date)              AS month_start,
    TO_CHAR(o.order_date, 'YYYY-MM')               AS year_month,
    EXTRACT(YEAR  FROM o.order_date)::INT           AS year,
    EXTRACT(MONTH FROM o.order_date)::INT           AS month,
    o.channel,
    o.customer_id,
    c.name                                          AS customer_name,
    c.country,
    c.segment,
    o.sku,
    p.category,
    p.active                                        AS product_active,
    o.quantity,
    o.unit_price,
    ROUND(o.quantity * o.unit_price, 2)             AS revenue,
    p.cost                                          AS unit_cost,
    ROUND(o.quantity * p.cost, 2)                   AS total_cost,
    ROUND((o.quantity * o.unit_price)
        - (o.quantity * p.cost), 2)                AS margin,
    CASE
        WHEN (o.quantity * o.unit_price) > 0
        THEN ROUND(
            ((o.quantity * o.unit_price) - (o.quantity * p.cost))
            / (o.quantity * o.unit_price) * 100, 2)
        ELSE 0
    END                                             AS margin_pct
FROM stg_orders o
LEFT JOIN stg_customers c ON o.customer_id = c.customer_id
LEFT JOIN stg_products  p ON o.sku = p.sku;


-- ===========================================================================
-- SECCIÓN 1: KPIs GLOBALES — tarjetas del dashboard
-- ===========================================================================

-- 1.1 Ventas totales (revenue bruto)
SELECT
    ROUND(SUM(revenue), 2)      AS ventas_totales,
    ROUND(SUM(margin), 2)       AS margen_total,
    ROUND(SUM(margin)
        / NULLIF(SUM(revenue),0) * 100, 2) AS margen_pct,
    COUNT(DISTINCT order_id)    AS numero_pedidos,
    ROUND(SUM(revenue)
        / NULLIF(COUNT(DISTINCT order_id), 0), 2) AS ticket_promedio
FROM vw_sales_detail;


-- ===========================================================================
-- SECCIÓN 2: VENTAS POR MES
-- Para gráfico de línea/barra temporal en el dashboard.
-- ===========================================================================

SELECT
    year_month,
    month_start,
    COUNT(DISTINCT order_id)    AS numero_pedidos,
    ROUND(SUM(revenue), 2)      AS ventas_totales,
    ROUND(SUM(margin),  2)      AS margen_total,
    ROUND(SUM(revenue)
        / NULLIF(COUNT(DISTINCT order_id), 0), 2) AS ticket_promedio
FROM vw_sales_detail
GROUP BY year_month, month_start
ORDER BY month_start;


-- ===========================================================================
-- SECCIÓN 3: VENTAS POR CANAL
-- Canales presentes en los datos: ecommerce, wholesale, retail, export
-- ===========================================================================

SELECT
    channel,
    COUNT(DISTINCT order_id)    AS numero_pedidos,
    ROUND(SUM(revenue), 2)      AS ventas_totales,
    ROUND(SUM(margin),  2)      AS margen_total,
    ROUND(SUM(margin)
        / NULLIF(SUM(revenue),0) * 100, 2) AS margen_pct,
    ROUND(SUM(revenue)
        / NULLIF(COUNT(DISTINCT order_id), 0), 2) AS ticket_promedio
FROM vw_sales_detail
GROUP BY channel
ORDER BY ventas_totales DESC;


-- ===========================================================================
-- SECCIÓN 4: MARGEN POR CATEGORÍA DE PRODUCTO
-- Categorías: Gift Box, Seasonal, Standard, Luxury, Premium, Uncategorized
-- ===========================================================================

SELECT
    COALESCE(category, 'Uncategorized')   AS category,
    COUNT(DISTINCT order_id)              AS numero_pedidos,
    SUM(quantity)                         AS unidades_vendidas,
    ROUND(SUM(revenue), 2)               AS ventas_totales,
    ROUND(SUM(margin),  2)               AS margen_total,
    ROUND(SUM(margin)
        / NULLIF(SUM(revenue),0) * 100, 2) AS margen_pct
FROM vw_sales_detail
GROUP BY COALESCE(category, 'Uncategorized')
ORDER BY margen_total DESC;


-- ===========================================================================
-- SECCIÓN 5: TOP 10 CLIENTES POR INGRESOS
-- ===========================================================================

SELECT
    customer_id,
    customer_name,
    country,
    segment,
    COUNT(DISTINCT order_id)   AS numero_pedidos,
    SUM(quantity)              AS unidades_compradas,
    ROUND(SUM(revenue), 2)    AS ventas_totales,
    ROUND(SUM(margin),  2)    AS margen_generado,
    ROUND(SUM(revenue)
        / NULLIF(COUNT(DISTINCT order_id),0), 2) AS ticket_promedio
FROM vw_sales_detail
GROUP BY customer_id, customer_name, country, segment
ORDER BY ventas_totales DESC
LIMIT 10;


-- ===========================================================================
-- SECCIÓN 6: TOP 10 PRODUCTOS MÁS VENDIDOS (por unidades y por revenue)
-- ===========================================================================

-- Por unidades vendidas
SELECT
    sku,
    category,
    SUM(quantity)             AS unidades_vendidas,
    COUNT(DISTINCT order_id)  AS numero_pedidos,
    ROUND(SUM(revenue), 2)   AS ventas_totales,
    ROUND(SUM(margin),  2)   AS margen_total
FROM vw_sales_detail
GROUP BY sku, category
ORDER BY unidades_vendidas DESC
LIMIT 10;

-- Por revenue generado
SELECT
    sku,
    category,
    SUM(quantity)             AS unidades_vendidas,
    COUNT(DISTINCT order_id)  AS numero_pedidos,
    ROUND(SUM(revenue), 2)   AS ventas_totales,
    ROUND(SUM(margin),  2)   AS margen_total,
    ROUND(SUM(margin)
        / NULLIF(SUM(revenue),0)*100, 2) AS margen_pct
FROM vw_sales_detail
GROUP BY sku, category
ORDER BY ventas_totales DESC
LIMIT 10;


-- ===========================================================================
-- SECCIÓN 7: VENTAS POR PAÍS
-- Filtro de mapa geográfico en el dashboard.
-- ===========================================================================

SELECT
    country,
    COUNT(DISTINCT customer_id) AS clientes_unicos,
    COUNT(DISTINCT order_id)    AS numero_pedidos,
    ROUND(SUM(revenue), 2)     AS ventas_totales,
    ROUND(SUM(margin),  2)     AS margen_total
FROM vw_sales_detail
GROUP BY country
ORDER BY ventas_totales DESC;


-- ===========================================================================
-- SECCIÓN 8: VENTAS POR SEGMENTO DE CLIENTE
-- ===========================================================================

SELECT
    segment,
    COUNT(DISTINCT customer_id) AS clientes_unicos,
    COUNT(DISTINCT order_id)    AS numero_pedidos,
    ROUND(SUM(revenue), 2)     AS ventas_totales,
    ROUND(SUM(margin),  2)     AS margen_total,
    ROUND(SUM(revenue)
        / NULLIF(COUNT(DISTINCT order_id),0), 2) AS ticket_promedio
FROM vw_sales_detail
GROUP BY segment
ORDER BY ventas_totales DESC;


-- ===========================================================================
-- SECCIÓN 9: CONSULTAS CON FILTROS — plantillas parametrizables
-- En producción reemplazar los literales por parámetros ($1, $2, etc.)
-- ===========================================================================

-- 9.1 KPIs filtrados por rango de fecha y canal
SELECT
    COUNT(DISTINCT order_id)    AS numero_pedidos,
    ROUND(SUM(revenue), 2)     AS ventas_totales,
    ROUND(SUM(margin),  2)     AS margen_total,
    ROUND(SUM(revenue)
        / NULLIF(COUNT(DISTINCT order_id),0), 2) AS ticket_promedio
FROM vw_sales_detail
WHERE order_date BETWEEN '2025-01-01' AND '2025-12-31'
  AND channel = 'ecommerce';          -- reemplazar por parámetro

-- 9.2 KPIs filtrados por categoría y país
SELECT
    category,
    country,
    ROUND(SUM(revenue), 2) AS ventas_totales,
    ROUND(SUM(margin),  2) AS margen_total
FROM vw_sales_detail
WHERE category = 'Luxury'             -- reemplazar por parámetro
  AND country  = 'Ecuador'            -- reemplazar por parámetro
GROUP BY category, country;


-- ===========================================================================
-- SECCIÓN 10: ANÁLISIS DE COHORT MENSUAL (retención de clientes)
-- Identifica en qué mes cada cliente hizo su primer pedido.
-- ===========================================================================

WITH first_order AS (
    SELECT
        customer_id,
        MIN(DATE_TRUNC('month', order_date)) AS cohort_month
    FROM stg_orders
    GROUP BY customer_id
),
cohort_data AS (
    SELECT
        f.cohort_month,
        DATE_TRUNC('month', o.order_date)          AS order_month,
        COUNT(DISTINCT o.customer_id)               AS active_customers
    FROM stg_orders o
    JOIN first_order f ON o.customer_id = f.customer_id
    GROUP BY f.cohort_month, DATE_TRUNC('month', o.order_date)
)
SELECT
    TO_CHAR(cohort_month, 'YYYY-MM')  AS cohort,
    TO_CHAR(order_month,  'YYYY-MM')  AS period,
    active_customers,
    ROUND(
        active_customers::NUMERIC
        / FIRST_VALUE(active_customers) OVER (
            PARTITION BY cohort_month ORDER BY order_month
        ) * 100, 1
    )                                 AS retention_pct
FROM cohort_data
ORDER BY cohort_month, order_month;
