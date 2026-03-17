# =============================================================================
# Desarrollado por: Ing. Kevin Fuel
# Archivo: dax_formulas.md
# Descripción: Guía completa de fórmulas DAX para Power BI — RoseAmor Dashboard
#              Basado en un modelo de estrella (Star Schema).
# =============================================================================

# Guía de Fórmulas DAX — RoseAmor Dashboard (Power BI)

## Modelo de Estrella (Star Schema)

```
                    ┌─────────────────┐
                    │  dim_calendar   │
                    │  (tabla fecha)  │
                    └────────┬────────┘
                             │ date_key
                             │
┌──────────────┐    ┌────────┴────────┐    ┌──────────────┐
│ dim_customers│────│   fact_orders   │────│ dim_products │
│ customer_id  │    │   order_id (PK) │    │  sku (PK)    │
│ name         │    │   customer_id   │    │  category    │
│ country      │    │   sku           │    │  cost        │
│ segment      │    │   order_date    │    │  active      │
└──────────────┘    │   channel       │    └──────────────┘
                    │   quantity      │
                    │   unit_price    │
                    │   revenue       │
                    └─────────────────┘
```

---

## 1. Tabla de Fechas (obligatoria en Power BI)

Crear con `CALENDARAUTO()` o con la siguiente medida de tabla calculada:

```dax
dim_calendar =
VAR MinDate = MIN(fact_orders[order_date])
VAR MaxDate = MAX(fact_orders[order_date])
RETURN
ADDCOLUMNS(
    CALENDAR(MinDate, MaxDate),
    "Year",         YEAR([Date]),
    "Month",        MONTH([Date]),
    "Month Name",   FORMAT([Date], "MMMM"),
    "Month Short",  FORMAT([Date], "MMM"),
    "Quarter",      "Q" & QUARTER([Date]),
    "Year-Month",   FORMAT([Date], "YYYY-MM"),
    "Week",         WEEKNUM([Date]),
    "Weekday",      FORMAT([Date], "dddd"),
    "Is Weekend",   IF(WEEKDAY([Date],2) >= 6, TRUE, FALSE)
)
```

---

## 2. KPIs Principales — Medidas DAX

### 2.1 Ventas Totales (Revenue)

```dax
Ventas Totales =
SUMX(
    fact_orders,
    fact_orders[quantity] * fact_orders[unit_price]
)
```

> Alternativa si ya tienes columna calculada `revenue`:
> ```dax
> Ventas Totales = SUM(fact_orders[revenue])
> ```

---

### 2.2 Costo Total

```dax
Costo Total =
SUMX(
    fact_orders,
    fact_orders[quantity] * RELATED(dim_products[cost])
)
```

---

### 2.3 Margen Total (Utilidad Bruta)

```dax
Margen Total =
[Ventas Totales] - [Costo Total]
```

---

### 2.4 Margen % (Porcentaje de Margen)

```dax
Margen % =
DIVIDE(
    [Margen Total],
    [Ventas Totales],
    0
)
```

> Formatear esta medida como **Porcentaje** en el panel de formato.

---

### 2.5 Número de Pedidos

```dax
Número de Pedidos =
DISTINCTCOUNT(fact_orders[order_id])
```

---

### 2.6 Ticket Promedio (Revenue / Pedidos)

```dax
Ticket Promedio =
DIVIDE(
    [Ventas Totales],
    [Número de Pedidos],
    0
)
```

---

### 2.7 Unidades Vendidas

```dax
Unidades Vendidas =
SUM(fact_orders[quantity])
```

---

## 3. Comparativas Temporales (Time Intelligence)

> ⚠️ Requiere tabla `dim_calendar` marcada como **Tabla de Fechas** en Power BI.

### 3.1 Ventas Mes Anterior

```dax
Ventas Mes Anterior =
CALCULATE(
    [Ventas Totales],
    PREVIOUSMONTH(dim_calendar[Date])
)
```

### 3.2 Variación MoM (Month over Month)

```dax
Variación MoM =
VAR VentasActual   = [Ventas Totales]
VAR VentasAnterior = [Ventas Mes Anterior]
RETURN
DIVIDE(
    VentasActual - VentasAnterior,
    VentasAnterior,
    BLANK()
)
```

> Formatear como Porcentaje. Usar flechas condicionales en tarjetas.

### 3.3 Ventas Año Anterior (YoY)

```dax
Ventas Año Anterior =
CALCULATE(
    [Ventas Totales],
    SAMEPERIODLASTYEAR(dim_calendar[Date])
)
```

### 3.4 Variación YoY

```dax
Variación YoY =
DIVIDE(
    [Ventas Totales] - [Ventas Año Anterior],
    [Ventas Año Anterior],
    BLANK()
)
```

### 3.5 Ventas Acumuladas en el Año (YTD)

```dax
Ventas YTD =
CALCULATE(
    [Ventas Totales],
    DATESYTD(dim_calendar[Date])
)
```

### 3.6 Margen Acumulado YTD

```dax
Margen YTD =
CALCULATE(
    [Margen Total],
    DATESYTD(dim_calendar[Date])
)
```

---

## 4. Medidas para Rankings (Top N)

### 4.1 Ranking de Clientes por Revenue

```dax
Ranking Cliente Revenue =
IF(
    HASONEVALUE(dim_customers[customer_id]),
    RANKX(
        ALL(dim_customers[customer_id]),
        [Ventas Totales],
        ,
        DESC,
        DENSE
    )
)
```

> Usar con filtro visual `Ranking Cliente Revenue <= 10` para Top 10.

### 4.2 Ranking de Productos por Unidades

```dax
Ranking Producto Unidades =
IF(
    HASONEVALUE(fact_orders[sku]),
    RANKX(
        ALL(fact_orders[sku]),
        [Unidades Vendidas],
        ,
        DESC,
        DENSE
    )
)
```

---

## 5. Medidas de Formato Condicional

### 5.1 Color semáforo para margen %

```dax
Color Margen =
SWITCH(
    TRUE(),
    [Margen %] >= 0.70, "#27AE60",   -- Verde: margen excelente (>=70%)
    [Margen %] >= 0.50, "#F39C12",   -- Naranja: margen aceptable
    "#E74C3C"                         -- Rojo: margen bajo (<50%)
)
```

### 5.2 Flecha tendencia MoM

```dax
Flecha MoM =
IF(
    [Variación MoM] > 0,
    "▲ " & FORMAT([Variación MoM], "0.0%"),
    "▼ " & FORMAT([Variación MoM], "0.0%")
)
```

---

## 6. Parámetros de filtro dinámico (What-if)

```dax
-- Parámetro: umbral de margen mínimo (crear desde Modelado > Parámetro)
Umbral Margen = GENERATESERIES(0, 1, 0.05)

-- Medida para filtrar productos sobre el umbral
Sobre Umbral =
[Margen %] >= SELECTEDVALUE('Umbral Margen'[Umbral Margen Value])
```

---

## 7. Checklist de configuración en Power BI

| Paso | Acción |
|------|--------|
| 1 | Importar `stg_orders`, `stg_customers`, `stg_products` desde SQLite o CSV limpios |
| 2 | Crear `dim_calendar` con `CALENDARAUTO()` |
| 3 | Marcar `dim_calendar` como **Tabla de Fechas** (campo: `Date`) |
| 4 | Crear relaciones: `fact_orders[customer_id]` → `dim_customers[customer_id]` |
| 5 | Crear relaciones: `fact_orders[sku]` → `dim_products[sku]` |
| 6 | Crear relaciones: `fact_orders[order_date]` → `dim_calendar[Date]` |
| 7 | Todas las relaciones: **Many-to-One**, dirección filtro **Single** |
| 8 | Crear todas las medidas en una tabla separada llamada `_Medidas` |
| 9 | Activar **Vista de segmentación** para filtros: canal, categoría, país |
| 10 | Publicar en Power BI Service y compartir enlace |
