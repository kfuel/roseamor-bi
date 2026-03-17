# 🌹 RoseAmor — Pipeline BI & Dashboard de Ventas

> **Desarrollado por: Ing. Kevin Fuel**

---

## Tabla de Contenidos

1. [Descripción del Proyecto](#1-descripción-del-proyecto)
2. [Arquitectura y Flujo de Datos](#2-arquitectura-y-flujo-de-datos)
3. [Hallazgos y Limpieza de Datos](#3-hallazgos-y-limpieza-de-datos)
4. [Limpieza en Power Query](#4-limpieza-en-power-query)
5. [Modelo de Datos](#5-modelo-de-datos)
6. [Medidas DAX](#6-medidas-dax)
7. [Dashboard Power BI](#7-dashboard-power-bi)
8. [App Web — Registro de Pedidos](#8-app-web--registro-de-pedidos)
9. [Consultas SQL](#9-consultas-sql)
10. [Cómo Ejecutar](#10-cómo-ejecutar)
11. [Proceso de Actualización](#11-proceso-de-actualización)
12. [Estructura del Repositorio](#12-estructura-del-repositorio)
13. [Stack Tecnológico](#13-stack-tecnológico)

---

## 1. Descripción del Proyecto

Solución completa de ingeniería de datos y Business Intelligence para **RoseAmor**, que incluye:

- **Limpieza de datos** directamente en Power Query (sin scripts externos obligatorios)
- **Pipeline ETL** en Python/Pandas como alternativa automatizada
- **Dashboard interactivo** en Power BI con paleta estilo Apple
- **Tarjetas KPI** personalizadas con HTML Content (Nova Silva)
- **App web** en Streamlit para registrar nuevos pedidos
- **Consultas SQL** para todos los KPIs del negocio
- **Dashboard de verificación** HTML con datos reales calculados

### Datos fuente

| Archivo | Registros crudos | Registros limpios | Descripción |
|---|---|---|---|
| `orders.csv` | 1,515 | **1,476** | Pedidos de venta 2024–2026 |
| `customers.csv` | 200 | **200** | Clientes de 10 países |
| `products.csv` | 60 | **60** | Catálogo con 5 categorías |

---

## 2. Arquitectura y Flujo de Datos

```
┌──────────────────────────────────────────────┐
│                  CAPA RAW                    │
│  orders.csv / customers.csv / products.csv   │
│  (archivos originales — nunca se modifican)  │
└──────────────────┬───────────────────────────┘
                   │
       ┌───────────┴────────────┐
       ▼                        ▼
Power Query (Power BI)     etl_process.py
Limpieza visual            Limpieza Python
       │                        │
       └───────────┬────────────┘
                   ▼
┌──────────────────────────────────────────────┐
│                CAPA STAGING                  │
│  orders limpio    → 1,476 filas              │
│  customers limpio → 200 filas                │
│  products limpio  → 60 filas                 │
└──────────────────┬───────────────────────────┘
                   │
      ┌────────────┼────────────┐
      ▼            ▼            ▼
  kpis.sql      app.py     Power BI
  Análisis    Registro    Dashboard
```

---

## 3. Hallazgos y Limpieza de Datos

### orders.csv — 1,515 → 1,476 registros limpios

| Problema | Cantidad | Solución | Razón |
|---|---|---|---|
| Filas duplicadas (mismo `order_id`) | 15 | Eliminar | Redundancias exactas |
| Fechas imposibles `2025-13-40` | 6 | Eliminar | No se puede inferir fecha válida |
| Nulos en `unit_price` | 10 | Eliminar | Sin precio no hay revenue |
| Cantidades negativas | 8 | Eliminar | Sin tipo de orden no distingue devolución |
| Fecha con hora `2025-05-28 00:00:00` | Todos | Extraer 10 chars | Power Query no parsea datetime directo |
| Decimales con punto `36.58` | Todos | Cultura `"en-US"` | Ecuador usa coma, CSV usa punto |

### customers.csv — 200 registros, sin pérdidas

| Problema | Cantidad | Solución |
|---|---|---|
| Nulos en `country` | 5 | Imputar `Unknown` |
| Nulos en `segment` | 5 | Imputar `Unknown` |

### products.csv — 60 registros, sin pérdidas

| Problema | Cantidad | Solución |
|---|---|---|
| Nulos en `category` | 2 | Imputar `Uncategorized` |
| Costos negativos (`-6.94`) | 3 | Valor absoluto |

---

## 4. Limpieza en Power Query

### orders — Editor Avanzado

```powerquery
let
    Origen = Csv.Document(File.Contents("ruta\data\orders.csv"),
        [Delimiter=",",Columns=7,Encoding=65001,QuoteStyle=QuoteStyle.None]),
    Encabezados = Table.PromoteHeaders(Origen,[PromoteAllScalars=true]),
    TiposCambiados = Table.TransformColumnTypes(Encabezados,
        {{"order_id",type text},{"customer_id",type text},{"sku",type text},
         {"quantity",Int64.Type},{"unit_price",type number},
         {"order_date",type text},{"channel",type text}},"en-US"),
    SinDuplicados = Table.Distinct(TiposCambiados,{"order_id"}),
    FechaParseada = Table.AddColumn(SinDuplicados,"order_date_parsed",
        each let S=Text.Start(Text.Trim([order_date]),10),P=Text.Split(S,"-"),
            V=List.Count(P)=3 and Number.From(P{1})<=12 and Number.From(P{2})<=31,
            R=if V then try Date.FromText(S) otherwise null else null in R,
        type nullable date),
    SinFechasInvalidas  = Table.SelectRows(FechaParseada,each [order_date_parsed]<>null),
    SinColumna          = Table.RemoveColumns(SinFechasInvalidas,{"order_date"}),
    FechaRenombrada     = Table.RenameColumns(SinColumna,{{"order_date_parsed","order_date"}}),
    SinNulosPrice       = Table.SelectRows(FechaRenombrada,each [unit_price]<>null),
    SinQtyNegativa      = Table.SelectRows(SinNulosPrice,each [quantity]>0),
    SinPrecioNegativo   = Table.SelectRows(SinQtyNegativa,each [unit_price]>0),
    CanalNormalizado    = Table.TransformColumns(SinPrecioNegativo,{{"channel",Text.Lower,type text}}),
    TiposFinales        = Table.TransformColumnTypes(CanalNormalizado,
        {{"order_date",type date},{"quantity",Int64.Type},{"unit_price",type number}})
in TiposFinales
```

### customers — Editor Avanzado

```powerquery
let
    Origen           = Csv.Document(File.Contents("ruta\data\customers.csv"),
        [Delimiter=",",Columns=5,Encoding=65001,QuoteStyle=QuoteStyle.None]),
    Encabezados      = Table.PromoteHeaders(Origen,[PromoteAllScalars=true]),
    TiposCambiados   = Table.TransformColumnTypes(Encabezados,
        {{"customer_id",type text},{"name",type text},{"country",type text},
         {"segment",type text},{"created_at",type date}}),
    CountryLimpio    = Table.ReplaceValue(TiposCambiados,null,"Unknown",
        Replacer.ReplaceValue,{"country"}),
    SegmentLimpio    = Table.ReplaceValue(CountryLimpio,null,"Unknown",
        Replacer.ReplaceValue,{"segment"}),
    TextoNormalizado = Table.TransformColumns(SegmentLimpio,
        {{"name",each Text.Proper(Text.Trim(_)),type text},
         {"country",each Text.Proper(Text.Trim(_)),type text},
         {"segment",each Text.Proper(Text.Trim(_)),type text}})
in TextoNormalizado
```

### products — Editor Avanzado

```powerquery
let
    Origen           = Csv.Document(File.Contents("ruta\data\products.csv"),
        [Delimiter=",",Columns=4,Encoding=65001,QuoteStyle=QuoteStyle.None]),
    Encabezados      = Table.PromoteHeaders(Origen,[PromoteAllScalars=true]),
    TiposCambiados   = Table.TransformColumnTypes(Encabezados,
        {{"sku",type text},{"category",type text},
         {"cost",type number},{"active",type logical}},"en-US"),
    CategoryLimpia   = Table.ReplaceValue(TiposCambiados,null,"Uncategorized",
        Replacer.ReplaceValue,{"category"}),
    CostosCorregidos = Table.TransformColumns(CategoryLimpia,{{"cost",Number.Abs,type number}}),
    CategoryNorm     = Table.TransformColumns(CostosCorregidos,
        {{"category",each Text.Proper(Text.Trim(_)),type text}})
in CategoryNorm
```

---

## 5. Modelo de Datos — Star Schema

```
              ┌─────────────────┐
              │  dim_calendar   │
              │  Date (PK)      │
              └────────┬────────┘
                       │ *:1
┌─────────────┐  ┌─────┴───────┐  ┌─────────────┐
│  customers  │  │   orders    │  │  products   │
│customer_id◄─┤──│customer_id  │──►│sku (PK)     │
│name         │  │sku          │  │category     │
│country      │  │order_date   │  │cost         │
│segment      │  │channel      │  │active       │
└─────────────┘  │quantity     │  └─────────────┘
                 │unit_price   │
                 └─────────────┘
```

---

## 6. Medidas DAX

```dax
Ventas Totales      = SUMX(orders, orders[quantity] * orders[unit_price])
Costo Total         = SUMX(orders, orders[quantity] * RELATED(products[cost]))
Margen Total        = [Ventas Totales] - [Costo Total]
Margen %            = DIVIDE([Margen Total], [Ventas Totales], 0)
Número de Pedidos   = DISTINCTCOUNT(orders[order_id])
Ticket Promedio     = DIVIDE([Ventas Totales], [Número de Pedidos], 0)
Unidades Vendidas   = SUM(orders[quantity])
Clientes Activos    = DISTINCTCOUNT(orders[customer_id])
Ventas YTD          = CALCULATE([Ventas Totales], DATESYTD(dim_calendar[Date]))
Ventas Mes Anterior = CALCULATE([Ventas Totales], PREVIOUSMONTH(dim_calendar[Date]))
Variación MoM       = DIVIDE([Ventas Totales]-[Ventas Mes Anterior],[Ventas Mes Anterior],BLANK())
```

Columna calculada en orders:
```dax
revenue = orders[quantity] * orders[unit_price]
```

---

## 7. Dashboard Power BI

### Tema aplicado: `RoseAmor_Theme.json` — paleta Apple

| Color | Hex | Uso |
|---|---|---|
| Fondo lienzo | `#F5F5F7` | Background |
| Tarjetas | `#FFFFFF` | Cards |
| Texto | `#1D1D1F` | Títulos |
| Rojo Apple | `#FF3B30` | Ventas / acento |
| Naranja Apple | `#FF9500` | Margen |
| Verde Apple | `#34C759` | Pedidos |
| Azul Apple | `#007AFF` | Ticket |
| Púrpura Apple | `#AF52DE` | Clientes |

### Tarjetas KPI (HTML Content — Nova Silva)

Las 5 medidas `Card_*` en `docs/cards_powerbi_dax.txt` generan HTML dinámico con diseño Apple que responde a todos los filtros del dashboard.

### Filtros implementados

Rango de fecha · Canal · Categoría · País

---

## 8. App Web — Registro de Pedidos

```bash
pip install -r requirements.txt
streamlit run app.py
# Abre: http://localhost:8501
```

Data guardada en: `roseamor.db` → tabla `stg_orders`

---

## 9. Consultas SQL

Ver `sql/kpis.sql` — compatible PostgreSQL/SQLite.

Incluye: KPIs globales, ventas por mes, por canal, margen por categoría, Top 10 clientes, Top 10 productos, ventas por país, análisis de cohorte.

---

## 10. Cómo Ejecutar

### Power BI (opción principal)

```
1. Abrir Power BI Desktop
2. Obtener datos → Texto/CSV → importar los 3 CSV de data/
3. Editor Avanzado → pegar código Power Query de cada tabla
4. Cerrar y aplicar
5. Vista → Temas → RoseAmor_Theme.json
6. Crear relaciones en Vista Modelo
7. Modelado → Nueva tabla → pegar dim_calendar DAX
8. Modelado → Nueva medida → crear todas las medidas DAX
9. Construir visuales según docs/guia_powerbi.md
```

### Python ETL (opcional)

```bash
python etl_process.py       # Limpia y carga a SQLite
python export_clean_csv.py  # Exporta CSVs limpios
streamlit run app.py        # App web
```

---

## 11. Proceso de Actualización

```bash
# 1. Reemplazar CSV nuevo en data/
# 2. En Power BI → Inicio → Actualizar
# Power Query re-ejecuta la limpieza automáticamente ✅
```

Checklist:
- [ ] orders muestra 1,476+ filas
- [ ] KPIs cambiaron coherentemente
- [ ] No hay fechas nulas
- [ ] Top 10 muestra exactamente 10 registros
- [ ] Relaciones activas en Vista Modelo

---

## 12. Estructura del Repositorio

```
roseamor-bi/
├── RoseAmor_Dashboard.pbix
├── RoseAmor_Dashboard_Light.html
├── RoseAmor_Verificacion.html
├── RoseAmor_Theme.json
├── etl_process.py
├── export_clean_csv.py
├── app.py
├── requirements.txt
├── README.md
├── data/
│   ├── orders.csv
│   ├── customers.csv
│   ├── products.csv
│   ├── clean_orders.csv
│   ├── clean_customers.csv
│   └── clean_products.csv
├── sql/
│   └── kpis.sql
└── docs/
    ├── guia_powerbi.md
    ├── dax_formulas.md
    ├── cards_powerbi_dax.txt
    └── title_card_powerbi.txt
```

---

## 13. Stack Tecnológico

| Capa | Tecnología |
|---|---|
| Limpieza visual | Power Query (M Language) |
| ETL alternativo | Python 3.12, Pandas, NumPy |
| Base de datos | SQLite (local) / PostgreSQL (producción) |
| App web | Streamlit |
| BI Dashboard | Power BI Desktop |
| Fórmulas BI | DAX |
| Tarjetas custom | HTML Content — Nova Silva |
| Tema visual | JSON Theme (paleta Apple) |
| Versiones | Git / GitHub |

---

## KPIs de Referencia

| Métrica | Valor |
|---|---|
| Pedidos limpios | **1,476** |
| Ventas totales | **$1,545,647.75** |
| Margen total | **$1,028,567.26** |
| Margen % | **66.5%** |
| Ticket promedio | **$1,047.19** |
| Clientes activos | **200** |
| Canal líder | **ecommerce ($545,779)** |
| País líder | **France ($211,875)** |
| Categoría líder | **Standard ($468,919)** |
| Producto top | **SKU0021 — Luxury ($40,710)** |

---

*Desarrollado por: Ing. Kevin Fuel — RoseAmor Sales Intelligence 2024–2026*
