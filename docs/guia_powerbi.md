# =============================================================================
# Desarrollado por: Ing. Kevin Fuel
# Archivo: docs/guia_powerbi.md
# Descripción: Guía paso a paso para construir el dashboard RoseAmor en Power BI
#              Basado en datos reales: 1,476 pedidos | $1,545,647 en ventas
# =============================================================================

# Guía Power BI — RoseAmor Dashboard

---

## PRE-REQUISITO: Generar los CSV limpios

Antes de abrir Power BI, ejecuta el ETL para obtener los datos limpios:

```bash
python etl_process.py
```

Esto genera `roseamor.db`. Ahora exporta los CSV limpios con este script:

```python
# Ejecutar: python export_clean_csv.py
import sqlite3, pandas as pd

conn = sqlite3.connect("roseamor.db")
pd.read_sql("SELECT * FROM stg_orders",    conn).to_csv("data/clean_orders.csv",    index=False)
pd.read_sql("SELECT * FROM stg_customers", conn).to_csv("data/clean_customers.csv", index=False)
pd.read_sql("SELECT * FROM stg_products",  conn).to_csv("data/clean_products.csv",  index=False)
conn.close()
print("CSV limpios exportados en data/")
```

Tendrás:
- `data/clean_orders.csv`    → 1,476 filas
- `data/clean_customers.csv` → 200 filas
- `data/clean_products.csv`  → 60 filas

---

## PASO 1 — Abrir Power BI e importar los datos

1. Abre **Power BI Desktop**
2. Click en **Obtener datos** → **Texto/CSV**
3. Importa los 3 archivos en este orden:
   - `clean_orders.csv`
   - `clean_customers.csv`
   - `clean_products.csv`
4. En cada archivo, click **Transformar datos** para ir al Editor de Power Query

---

## PASO 2 — Power Query: ajustes de tipos de datos

### Tabla: clean_orders
| Columna | Tipo correcto |
|---|---|
| order_id | Texto |
| customer_id | Texto |
| sku | Texto |
| quantity | Número entero |
| unit_price | Número decimal |
| order_date | Fecha |
| channel | Texto |
| revenue | Número decimal |
| year_month | Texto |

**Pasos en Power Query para clean_orders:**
1. Seleccionar columna `order_date` → clic derecho → **Cambiar tipo** → **Fecha**
2. Seleccionar `quantity` → **Número entero**
3. Seleccionar `unit_price` y `revenue` → **Número decimal fijo**
4. Click **Cerrar y aplicar**

### Tabla: clean_customers
| Columna | Tipo correcto |
|---|---|
| customer_id | Texto |
| name | Texto |
| country | Texto |
| segment | Texto |
| created_at | Fecha |

### Tabla: clean_products
| Columna | Tipo correcto |
|---|---|
| sku | Texto |
| category | Texto |
| cost | Número decimal |
| active | Verdadero/Falso |

---

## PASO 3 — Crear la tabla de fechas (dim_calendar)

En Power BI: **Modelado** → **Nueva tabla** → pegar esta fórmula DAX:

```dax
dim_calendar =
VAR MinDate = MIN(clean_orders[order_date])
VAR MaxDate = MAX(clean_orders[order_date])
RETURN
ADDCOLUMNS(
    CALENDAR(MinDate, MaxDate),
    "Year",         YEAR([Date]),
    "Month",        MONTH([Date]),
    "Month Name",   FORMAT([Date], "MMMM"),
    "Month Short",  FORMAT([Date], "MMM"),
    "Quarter",      "Q" & QUARTER([Date]),
    "Year-Month",   FORMAT([Date], "YYYY-MM"),
    "Sort Month",   YEAR([Date]) * 100 + MONTH([Date])
)
```

Luego: click derecho en `dim_calendar` → **Marcar como tabla de fechas** → campo: **Date**

---

## PASO 4 — Crear las relaciones (Vista Modelo)

Ir a **Vista Modelo** (ícono de diagrama en la barra izquierda).

Crear estas 3 relaciones arrastrando columnas:

| Desde (Many) | Hacia (One) | Cardinalidad | Filtro cruzado |
|---|---|---|---|
| `clean_orders[customer_id]` | `clean_customers[customer_id]` | Varios a uno (*:1) | Único |
| `clean_orders[sku]` | `clean_products[sku]` | Varios a uno (*:1) | Único |
| `clean_orders[order_date]` | `dim_calendar[Date]` | Varios a uno (*:1) | Único |

✅ El modelo debe verse como una estrella con `clean_orders` en el centro.

---

## PASO 5 — Crear las medidas DAX

Crear una tabla vacía para organizar las medidas:
**Modelado** → **Nueva tabla** → escribir: `_Medidas = {""}`

Luego crear cada medida con **Nueva medida**:

### 5.1 Ventas Totales
```dax
Ventas Totales =
SUMX(clean_orders, clean_orders[quantity] * clean_orders[unit_price])
```

### 5.2 Costo Total
```dax
Costo Total =
SUMX(
    clean_orders,
    clean_orders[quantity] * RELATED(clean_products[cost])
)
```

### 5.3 Margen Total
```dax
Margen Total = [Ventas Totales] - [Costo Total]
```

### 5.4 Margen %
```dax
Margen % = DIVIDE([Margen Total], [Ventas Totales], 0)
```
> Formatear como Porcentaje desde el panel Formato

### 5.5 Número de Pedidos
```dax
Número de Pedidos = DISTINCTCOUNT(clean_orders[order_id])
```

### 5.6 Ticket Promedio
```dax
Ticket Promedio = DIVIDE([Ventas Totales], [Número de Pedidos], 0)
```

### 5.7 Unidades Vendidas
```dax
Unidades Vendidas = SUM(clean_orders[quantity])
```

### 5.8 Ventas Mes Anterior
```dax
Ventas Mes Anterior =
CALCULATE([Ventas Totales], PREVIOUSMONTH(dim_calendar[Date]))
```

### 5.9 Variación MoM %
```dax
Variación MoM =
DIVIDE(
    [Ventas Totales] - [Ventas Mes Anterior],
    [Ventas Mes Anterior],
    BLANK()
)
```

### 5.10 Ventas YTD
```dax
Ventas YTD =
CALCULATE([Ventas Totales], DATESYTD(dim_calendar[Date]))
```

---

## PASO 6 — Construir el Dashboard (Página 1: Resumen Ejecutivo)

### 6.1 Configurar el lienzo
- **Vista** → **Tamaño de página** → **16:9** (1280 x 720 px)
- Fondo: color `#1a1a2e` (azul oscuro) o blanco, según preferencia

### 6.2 Agregar las 4 tarjetas KPI (parte superior)

Insertar 4 veces: **Insertar** → **Visualizaciones** → **Tarjeta**

| Tarjeta | Medida | Formato |
|---|---|---|
| 1 | Ventas Totales | Moneda, 2 decimales |
| 2 | Margen Total | Moneda, 2 decimales |
| 3 | Número de Pedidos | Número entero |
| 4 | Ticket Promedio | Moneda, 2 decimales |

Alinearlas horizontalmente en la parte superior del lienzo.

**Valores de referencia esperados:**
- Ventas Totales: **$1,545,647.75**
- Margen Total: **$1,028,567.26**
- Número de Pedidos: **1,476**
- Ticket Promedio: **$1,047.19**

---

### 6.3 Gráfico: Ventas por Mes (línea)

**Visualización:** Gráfico de líneas

| Campo | Configuración |
|---|---|
| Eje X | `dim_calendar[Year-Month]` |
| Eje Y | `[Ventas Totales]` |
| Línea secundaria (opcional) | `[Margen Total]` |

- Ordenar eje X por `Sort Month` para orden cronológico correcto
- Título: **"Evolución de Ventas Mensuales"**

---

### 6.4 Gráfico: Ventas por Canal (barra)

**Visualización:** Gráfico de barras apiladas

| Campo | Configuración |
|---|---|
| Eje Y | `clean_orders[channel]` |
| Valores X | `[Ventas Totales]` |
| Leyenda (opcional) | `clean_products[category]` |

Canales en los datos: `ecommerce`, `wholesale`, `retail`, `export`

Valores esperados:
- ecommerce: ~$545,779
- wholesale: ~$395,451
- retail: ~$394,432
- export: ~$209,985

---

### 6.5 Gráfico: Margen por Categoría (dona o barra)

**Visualización:** Gráfico de anillos (dona)

| Campo | Configuración |
|---|---|
| Leyenda | `clean_products[category]` |
| Valores | `[Margen Total]` |

Categorías: Gift Box, Seasonal, Standard, Luxury, Premium, Uncategorized

---

### 6.6 Tabla: Top 10 Clientes por Ingresos

**Visualización:** Tabla o Gráfico de barras horizontal

Campos a mostrar:
| Columna | Fuente |
|---|---|
| customer_id | `clean_customers[customer_id]` |
| Nombre | `clean_customers[name]` |
| País | `clean_customers[country]` |
| Segmento | `clean_customers[segment]` |
| Ventas Totales | `[Ventas Totales]` |
| Número de Pedidos | `[Número de Pedidos]` |

**Para limitar a Top 10:**
- En el panel de filtros del visual → **Ventas Totales** → **Top N** → 10 → por `[Ventas Totales]`

---

### 6.7 Tabla: Top 10 Productos más Vendidos

**Visualización:** Tabla

Campos:
| Columna | Fuente |
|---|---|
| SKU | `clean_orders[sku]` |
| Categoría | `clean_products[category]` |
| Unidades Vendidas | `[Unidades Vendidas]` |
| Ventas Totales | `[Ventas Totales]` |
| Margen Total | `[Margen Total]` |
| Margen % | `[Margen %]` |

Filtro Top 10: igual que clientes, por `[Unidades Vendidas]`

---

## PASO 7 — Agregar los Filtros (Slicers)

Insertar 4 segmentaciones: **Insertar** → **Segmentación de datos**

| Slicer | Campo | Tipo |
|---|---|---|
| 📅 Rango de fecha | `dim_calendar[Date]` | Entre (rango) |
| 📡 Canal | `clean_orders[channel]` | Lista |
| 🏷 Categoría | `clean_products[category]` | Lista |
| 🌍 País | `clean_customers[country]` | Lista / Desplegable |

**Configurar el slicer de fecha:**
- Click en el slicer → Panel formato → **Opciones de segmentación** → **Entre**
- Esto muestra dos calendarios para seleccionar fecha inicio y fin

---

## PASO 8 — Segunda Página (opcional pero recomendada)

Agregar una segunda página llamada **"Detalle por Cliente"** con:
- Tabla completa de todos los clientes con sus KPIs
- Gráfico de dispersión: Ventas vs Número de Pedidos (por cliente)
- Filtro por segmento y país

---

## PASO 9 — Formato y estética profesional

### Paleta de colores sugerida (marca RoseAmor)
| Uso | Color HEX |
|---|---|
| Color primario | `#C0392B` (rojo rosado) |
| Color secundario | `#E8D5D5` (rosa claro) |
| Fondo de tarjetas | `#FFFFFF` |
| Texto principal | `#2C3E50` |
| Acento positivo | `#27AE60` (verde) |
| Acento negativo | `#E74C3C` (rojo) |

### Pasos de formato recomendados:
1. **Fondo del lienzo:** Formato → Fondo → color `#F8F4F4`
2. **Título del reporte:** Insertar → Cuadro de texto → "🌹 RoseAmor — Dashboard de Ventas"
3. **Subtítulo:** "Desarrollado por: Ing. Kevin Fuel"
4. **Bordes redondeados** en todas las tarjetas: Panel formato → Borde → Radio: 8px
5. **Sombra** en tarjetas KPI para darles profundidad

---

## PASO 10 — Guardar y subir al repositorio

1. **Guardar el archivo:**
   - Archivo → Guardar como → `RoseAmor_Dashboard.pbix`
   - Guardarlo en la raíz del repositorio

2. **Subir a GitHub:**
```bash
git add RoseAmor_Dashboard.pbix
git commit -m "feat: dashboard Power BI completo - Ing. Kevin Fuel"
git push origin main
```

> ⚠️ Los archivos .pbix pueden pesar entre 5–50 MB dependiendo del volumen de datos.
> Si GitHub rechaza el archivo por tamaño, usar **Git LFS**:
> ```bash
> git lfs install
> git lfs track "*.pbix"
> git add .gitattributes
> git add RoseAmor_Dashboard.pbix
> git commit -m "feat: dashboard Power BI con Git LFS"
> git push origin main
> ```

---

## Checklist final antes de entregar

- [ ] Las 4 tarjetas KPI muestran los valores correctos
- [ ] El gráfico de ventas por mes muestra datos de 2024 y 2025
- [ ] El slicer de fechas funciona y filtra todos los visuales
- [ ] El slicer de canal filtra correctamente (ecommerce/wholesale/retail/export)
- [ ] El slicer de categoría filtra los gráficos
- [ ] El slicer de país filtra el Top 10 de clientes
- [ ] El Top 10 clientes muestra exactamente 10 registros
- [ ] El Top 10 productos muestra exactamente 10 registros
- [ ] El archivo se llama exactamente `RoseAmor_Dashboard.pbix`
- [ ] El archivo está en la raíz del repositorio GitHub

---

## Valores de validación (para verificar que el .pbix está correcto)

Al abrir el dashboard sin ningún filtro aplicado, debes ver:

| KPI | Valor esperado |
|---|---|
| Ventas Totales | $1,545,647.75 |
| Margen Total | $1,028,567.26 |
| Margen % | 66.5% |
| Número de Pedidos | 1,476 |
| Ticket Promedio | $1,047.19 |
| Canal líder | ecommerce |
| Categoría más rentable | (verificar con el gráfico de dona) |

Si los números coinciden → el modelo de datos y las relaciones están correctos ✅
