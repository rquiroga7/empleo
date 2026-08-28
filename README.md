# Empleo formal y no formal en Argentina (2003-2026)

Analisis de la creacion anual de puestos de trabajo formales y no formales
por presidencia, a partir de datos oficiales del INDEC.

## Fuentes (INDEC)

1. **CGI - Cuenta de generacion del ingreso e insumo de mano de obra**
   (`https://www.indec.gob.ar/indec/web/Nivel4-Tema-3-9-49`)
   - Serie historica base 1993, anual 1993-2007: `data/cgi_cuadro2.xls`
     (`/ftp/nuevaweb/cuadros/17/cgi_cuadro2.xls`, "Estadisticas historicas")
   - Serie base 2004, trimestral 2016Q1-2026Q1: `data/serie_cgi_07_26.xls`
     (`/ftp/cuadros/economia/serie_cgi_07_26.xls`)
2. **EPH - Encuesta Permanente de Hogares** (relleno 2008-2015; la CGI no se
   publico durante la intervencion estadistica 2007-2015):
   - Poblacion ocupada, total aglomerados (trimestral, datos.gob.ar dataset 49)
   - Tasa de asalarizacion y % asalariados sin descuento jubilatorio
     (anual, datos.gob.ar dataset 52)

## Definiciones

- **Formal** = puestos asalariados registrados (CGI).
- **No formal** = asalariados no registrados + no asalariados (CGI).
- Relleno EPH 2008-2015: AR = Ocup x tasasal x (1 - sin_desc);
  ANR = Ocup x tasasal x sin_desc; NA = Ocup x (1 - tasasal).
- **Creados** (miles) = nivel(t) - nivel(t-1); por presidencia =
  nivel(fin mandato) - nivel(base), siempre dentro de la misma fuente.

## Cobertura

| Periodo | Fuente | Alcance |
|---|---|---|
| 2003-2007 | CGI base 1993 | Pais entero (economia total) |
| 2008-2015 | EPH (estimacion) | 31 aglomerados urbanos |
| 2016-2025 | CGI base 2004 | Pais entero (promedio anual de trimestres) |
| 2026 | CGI base 2004 | Solo 1T (provisorio) |

Las variaciones de 2008 y 2016 cruzan fuentes y NO representan cambios reales
de empleo (arteFactos de cobertura).

## Ejecucion

```
pip install pandas xlrd matplotlib
python src/build_empleo_serie.py
```

Salidas en `output/`:
- `empleo_anual.csv` / `.md`: niveles y creacion anual 2003-2026
- `empleo_por_presidencia.csv` / `.md`: creacion neta por presidencia
- `plot_empleo_creado.png`: grafico anual (panel superior) y por presidencia (panel inferior)

## Verificacion

- 2016-2025: los promedios anuales de trimestres coinciden con la columna
  "Total" oficial de la CGI.
- Trayectoria de los formales 2016-2025 consistente con la serie SIPA
  (datos.gob.ar): pico 2018, caida 2020 (COVID), recuperacion 2021-2023,
  declive 2024-2025.