"""
Empleo formal y no formal en Argentina (2003-2026), por presidencia.

Fuentes (INDEC):
  1) Cuenta de generacion del ingreso e insumo de mano de obra (CGI).
     - Serie historica base 1993, anual 1993-2007: cgi_cuadro2.xls
       https://www.indec.gob.ar/indec/web/Nivel4-Tema-3-9-49
     - Serie base 2004, trimestral 2016Q1-2026Q1: serie_cgi_07_26.xls
  2) Relleno 2008-2015 (la CGI no se publico durante la intervencion estadistica):
     - Poblacion ocupada total aglomerados EPH (trimestral, datos.gob.ar, dataset 49)
     - Tasa de asalarizacion y % asalariados sin descuento jubilatorio (anual, dataset 52)
     Estimacion propia: AR = Ocup x tasasal x (1 - sin_desc); ANR = Ocup x tasasal x sin_desc;
     NA = Ocup x (1 - tasasal).

Categorias (definicion de la CGI):
  AR  = puestos de trabajo asalariados REGISTRADOS  -> "formal"
  ANR = puestos de trabajo asalariados NO REGISTRADOS
  NA  = puestos de trabajo NO ASALARIADOS (cuentapropistas, patrones, familiares)
  "No formal" = ANR + NA.

Jobs created per year = nivel(t) - nivel(t-1), en miles de puestos.
"""
from __future__ import annotations

import io
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "output"

URLS = {
    "cgi_cuadro2.xls": "https://www.indec.gob.ar/ftp/nuevaweb/cuadros/17/cgi_cuadro2.xls",
    "serie_cgi_07_26.xls": "https://www.indec.gob.ar/ftp/cuadros/economia/serie_cgi_07_26.xls",
    "eph_ocupados.csv": "https://infra.datos.gob.ar/catalog/sspm/dataset/49/distribution/49.2/download/poblacion-total-aglomerados-eph-trimestral.csv",
    "tasas_asalarizacion.csv": "https://infra.datos.gob.ar/catalog/sspm/dataset/52/distribution/52.1/download/tasas-asalariados-asalariados-sin-descuento-jubilatorio-eph-anual.csv",
}

PRESIDENCIAS = {
    "Nestor Kirchner (2003-2007)": range(2003, 2008),
    "Cristina F. de Kirchner (2007-2015)": range(2008, 2016),
    "Mauricio Macri (2015-2019)": range(2016, 2020),
    "Alberto Fernandez (2019-2023)": range(2020, 2024),
    "Javier Milei (2023-2026)": range(2024, 2027),
}


def download(name: str) -> Path:
    dest = DATA / name
    if dest.exists():
        return dest
    print(f"Descargando {name} ...")
    req = urllib.request.Request(URLS[name], headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        dest.write_bytes(resp.read())
    return dest


# ---------------------------------------------------------------------------
# 1) CGI historica base 1993 (anual 1993-2007)
# ---------------------------------------------------------------------------
def parse_cgi_historica() -> pd.DataFrame:
    f = download("cgi_cuadro2.xls")
    df = pd.read_excel(f, sheet_name=0, header=None)
    years = pd.to_numeric(pd.Series(df.iloc[3, 1:]).astype(str).str.replace("*", "", regex=False),
                          errors="coerce").dropna().astype(int).reset_index(drop=True)
    labels = df.iloc[:, 0].astype(str).str.strip()
    rows = {
        "total": labels[labels == "Puestos de trabajo"].index[0],
        "AR": labels[labels == "Asalariados registrados"].index[0],
        "ANR": labels[labels == "Asalariados no registrados"].index[0],
        "NA": labels[labels == "No asalariados"].index[0],
    }
    out = pd.DataFrame({"anio": years})
    for key, r in rows.items():
        out[key] = df.iloc[r, 1:].values
    out = out[(out.anio >= 2002) & (out.anio <= 2007)].reset_index(drop=True)
    return out


# ---------------------------------------------------------------------------
# 2) CGI base 2004 (trimestral 2016Q1-2026Q1)
# ---------------------------------------------------------------------------
def _read_cgi_trimestral() -> pd.DataFrame:
    f = download("serie_cgi_07_26.xls")
    sheets = {"AR": "Puestos AR", "ANR": "Puestos ANR", "NA": "Puestos NA",
              "total": "Puestos"}
    recs = []
    for key, sheet in sheets.items():
        df = pd.read_excel(f, sheet_name=sheet, header=None)
        years_row = df.iloc[2]
        quarters_row = df.iloc[3]
        first_year = int(pd.to_numeric(pd.Series(years_row[2:]), errors="coerce").dropna().iloc[0])
        n_years = int((df.shape[1] - 2) / 6) + 1
        for i in range(n_years):
            yr = first_year + i
            q_cols = [2 + 6 * i + q for q in range(4)]
            if q_cols[0] >= df.shape[1]:
                continue
            for q in range(4):
                col = 2 + 6 * i + q
                if col >= df.shape[1]:
                    continue
                val = df.iloc[6, col]
                if pd.isna(val):
                    continue
                recs.append({"anio": yr, "trimestre": q + 1, "var": key, "value": float(val)})
    piv = pd.DataFrame(recs).pivot(index=["anio", "trimestre"], columns="var",
                                   values="value").reset_index()
    piv.columns.name = None
    return piv.sort_values(["anio", "trimestre"]).reset_index(drop=True)


def parse_cgi_reciente() -> pd.DataFrame:
    piv = _read_cgi_trimestral()
    piv["anual"] = piv["anio"]
    annual = piv.groupby("anio")[["AR", "ANR", "NA", "total"]].mean().reset_index()
    annual = annual.rename(columns={"anio": "anio"})
    annual["completo"] = piv.groupby("anio")["trimestre"].count().reindex(annual.anio).values
    return annual


# ---------------------------------------------------------------------------
# 3) EPH: ocupados + tasas (relleno 2008-2015)
# ---------------------------------------------------------------------------
def parse_eph() -> pd.DataFrame:
    f = download("eph_ocupados.csv")
    oc = pd.read_csv(f)
    oc["fecha"] = pd.to_datetime(oc["indice_tiempo"])
    oc["anio"] = oc["fecha"].dt.year
    ocupados = oc.groupby("anio")["total_aglomerados_eph_ocupados"].mean()

    t = download("tasas_asalarizacion.csv")
    tas = pd.read_csv(t)
    tas["anio"] = pd.to_datetime(tas["indice_tiempo"]).dt.year

    out = []
    for anio in range(2008, 2016):
        o = ocupados[anio]
        r = tas[tas.anio == anio].iloc[0]
        ar = o * r["tasa_asalarizacion"] * (1 - r["asalariados_sin_descuento_jubilatorio"])
        anr = o * r["tasa_asalarizacion"] * r["asalariados_sin_descuento_jubilatorio"]
        na = o * (1 - r["tasa_asalarizacion"])
        out.append({"anio": anio, "AR": ar, "ANR": anr, "NA": na, "total": ar + anr + na})
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# Ensamble de la serie anual
# ---------------------------------------------------------------------------
def build_serie() -> pd.DataFrame:
    hist = parse_cgi_historica()
    rec = parse_cgi_reciente()
    eph = parse_eph()

    hist = hist.assign(fuente="CGI base 1993 (anual)")
    eph = eph.assign(fuente="EPH urbano, estimacion")
    rec = rec[["anio", "AR", "ANR", "NA", "total"]].assign(
        fuente="CGI base 2004 (trimestral)")
    rec.loc[rec.anio == 2026, "fuente"] = "CGI base 2004 (trimestral, 1T provisorio)"

    serie = pd.concat([hist, eph, rec], ignore_index=True).sort_values("anio")
    serie = serie.reset_index(drop=True)
    serie["no_formal"] = serie["ANR"] + serie["NA"]
    serie["d_AR"] = serie["AR"].diff()
    serie["d_no_formal"] = serie["no_formal"].diff()
    serie["d_total"] = serie["total"].diff()

    pres = {}
    for name, rng in PRESIDENCIAS.items():
        for y in rng:
            pres[y] = name
    serie["presidencia"] = serie["anio"].map(pres)
    return serie


def fmt_thousands(v: float) -> str:
    return f"{v:,.0f}"


def main():
    serie = build_serie()
    OUT.mkdir(exist_ok=True)

    # ---------------- Tabla anual ----------------
    # 2002 solo se usa como base del delta 2003 (misma fuente CGI base 1993)
    tab = serie[serie.anio >= 2003].copy()
    cross = {2008, 2016}  # deltas que cruzan fuentes (EPH urbano <-> CGI pais entero)
    tab["marca"] = ""
    tab.loc[tab.anio == 2003, "marca"] = "*"
    tab.loc[tab.anio.isin(cross), "marca"] = "*"
    tab.loc[tab.anio == 2026, "marca"] = "*"

    cols = ["anio", "presidencia", "fuente", "AR", "no_formal", "total",
            "d_AR", "d_no_formal", "d_total", "marca"]
    out_tab = tab[cols].rename(columns={
        "anio": "Anio", "presidencia": "Presidencia", "fuente": "Fuente",
        "AR": "Formal (miles)", "no_formal": "No formal (miles)", "total": "Total (miles)",
        "d_AR": "Creados formales (miles)", "d_no_formal": "Creados no formales (miles)",
        "d_total": "Creados totales (miles)", "marca": "Nota"})
    out_tab.to_csv(OUT / "empleo_anual.csv", index=False, sep=";", encoding="utf-8-sig")

    md_lines = [
        "## Empleo formal y no formal por anio y presidencia (miles de puestos)",
        "",
        "Formal = puestos asalariados registrados. No formal = asalariados no registrados + no asalariados.",
        "Creados = nivel(t) - nivel(t-1), en miles.",
        "",
        "| Anio | Presidencia | Fuente | Formal | No formal | Total | Creados formales | Creados no formales | Creados totales | Nota |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for _, r in out_tab.iterrows():
        md_lines.append(
            f"| {int(r['Anio'])} | {r['Presidencia']} | {r['Fuente']} "
            f"| {fmt_thousands(r['Formal (miles)'])} | {fmt_thousands(r['No formal (miles)'])} "
            f"| {fmt_thousands(r['Total (miles)'])} | {fmt_thousands(r['Creados formales (miles)'])} "
            f"| {fmt_thousands(r['Creados no formales (miles)'])} | {fmt_thousands(r['Creados totales (miles)'])} "
            f"| {r['Nota']} |")
    md_lines += [
        "",
        "Notas:",
        "- * 2003: 'creados' comparado con 2002 (CGI base 1993, no se muestra el nivel 2002).",
        "- * 2008 y 2016: la variacion cruza fuentes con distinta cobertura (EPH urbano vs CGI pais entero); no son cambios reales de empleo.",
        "- 2008-2015: la CGI no se publico (intervencion estadistica 2007-2015); relleno con estimacion propia a partir de EPH de INDEC (ocupados x tasa de asalarizacion x descuento jubilatorio).",
        "- 2007: dato provisorio en la CGI base 1993.",
        "- 2016-2025: promedio anual de la serie trimestral CGI base 2004.",
        "- * 2026: solo 1T (provisorio); la variacion 2026 no es comparable con anios completos.",
    ]
    (OUT / "empleo_anual.md").write_text("\n".join(md_lines), encoding="utf-8")

    # ---------------- Tabla por presidencia ----------------
    # "Creados" = nivel ultimo anio del mandato - nivel anio base del mandato,
    # SIEMPRE dentro de la misma fuente para evitar artefactos de cobertura.
    PRES_BASE = [
        ("Nestor Kirchner (2003-2007)", 2002, 2007, "CGI base 1993"),
        ("Cristina F. de Kirchner (2007-2015)", 2008, 2015, "EPH urbano (estimacion)"),
        ("Mauricio Macri (2015-2019)", 2016, 2019, "CGI base 2004"),
        ("Alberto Fernandez (2019-2023)", 2019, 2023, "CGI base 2004"),
        ("Javier Milei (2023-2026)", 2023, 2025, "CGI base 2004"),
    ]
    pres_rows = []
    for name, base, fin, fuente in PRES_BASE:
        b = serie[serie.anio == base].iloc[0]
        f = serie[serie.anio == fin].iloc[0]
        pres_rows.append({
            "Presidencia": name,
            "Anios": f"{base + 1}-{fin}" if base == 2002 else f"{base}-{fin}",
            "Fuente del calculo": fuente,
            "Creados formales (miles)": f["AR"] - b["AR"],
            "Creados no formales (miles)": f["no_formal"] - b["no_formal"],
            "Creados totales (miles)": f["total"] - b["total"],
            "Formal inicio (miles)": b["AR"],
            "Formal fin (miles)": f["AR"],
            "No formal inicio (miles)": b["no_formal"],
            "No formal fin (miles)": f["no_formal"],
        })
    pres = pd.DataFrame(pres_rows)
    pres.to_csv(OUT / "empleo_por_presidencia.csv", index=False, sep=";",
                encoding="utf-8-sig")

    # ---------------- Tabla por presidencia, desglose anual ----------------
    # Creados anuales = nivel(t) - nivel(t-1), siempre dentro de la fuente del
    # mandato (misma regla de base que la tabla por presidencia).
    year_rows = []
    for name, base, fin, fuente in PRES_BASE:
        for y in range(base + 1, fin + 1):
            prev = serie[serie.anio == y - 1].iloc[0]
            cur = serie[serie.anio == y].iloc[0]
            year_rows.append({
                "Presidencia": name,
                "Anio": y,
                "Fuente del calculo": fuente,
                "Creados formales (miles)": cur["AR"] - prev["AR"],
                "Creados no formales (miles)": cur["no_formal"] - prev["no_formal"],
                "Creados totales (miles)": cur["total"] - prev["total"],
            })
    year = pd.DataFrame(year_rows)
    year.to_csv(OUT / "empleo_creado_anual_por_presidencia.csv", index=False,
                sep=";", encoding="utf-8-sig")

    md_year = [
        "## Empleo creado por anio dentro de cada presidencia (miles de puestos)",
        "",
        "Creados anuales = nivel(t) - nivel(t-1), siempre dentro de la misma fuente del mandato.",
        "La suma de los anios de cada presidencia coincide con la tabla 'Empleo creado por presidencia'.",
        "Para Milei (mandato en curso) se usan 2024-2025 (2026 es 1T provisorio).",
        "",
        "| Presidencia | Anio | Fuente del calculo | Creados formales | Creados no formales | Creados totales |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in year.iterrows():
        md_year.append(
            f"| {r['Presidencia']} | {int(r['Anio'])} | {r['Fuente del calculo']} "
            f"| {fmt_thousands(r['Creados formales (miles)'])} "
            f"| {fmt_thousands(r['Creados no formales (miles)'])} "
            f"| {fmt_thousands(r['Creados totales (miles)'])} |")
    for name, base, fin, fuente in PRES_BASE:
        sub = year[year.Presidencia == name]
        md_year.append(
            f"| **{name} (subtotal)** | {base + 1}-{fin} | {fuente} "
            f"| **{fmt_thousands(sub['Creados formales (miles)'].sum())}** "
            f"| **{fmt_thousands(sub['Creados no formales (miles)'].sum())}** "
            f"| **{fmt_thousands(sub['Creados totales (miles)'].sum())}** |")
    md_year += [
        "",
        "Advertencia de cobertura: Kirchner, Macri, Fernandez y Milei se calculan con la CGI (economia entera).",
        "CFK se calcula con EPH urbano (estimacion propia); sus niveles no son comparables con los de la CGI.",
    ]
    (OUT / "empleo_creado_anual_por_presidencia.md").write_text(
        "\n".join(md_year), encoding="utf-8")

    # ---------------- Tabla por presidencia, promedio por trimestre ----------------
    # Promedio por trimestre = (nivel ultimo trimestre del mandato - nivel del
    # trimestre base) / cantidad de trimestres del mandato. Se compara el mismo
    # trimestre en ambos extremos (Q4 vs Q4) para no mezclar estacionalidad.
    # Como el mandato de Milei no termino, el total acumulado no es comparable;
    # el promedio por trimestre si lo es.
    PERIODOS_TRIM = [
        ("Nestor Kirchner (2003-2007)", "2003-2007", "CGI base 1993", None, None, 2002, 2007, 20),
        ("Cristina F. de Kirchner (2007-2015)", "2008-2015", "EPH urbano (estimacion)", None, None, 2008, 2015, 32),
        ("Mauricio Macri (2015-2019)", "2016-2019", "CGI base 2004", (2016, 1), (2019, 4), None, None, 16),
        ("Alberto Fernandez (2019-2023)", "2019-2023", "CGI base 2004", (2019, 4), (2023, 4), None, None, 16),
        ("Javier Milei (2023-2026)", "2023-2025", "CGI base 2004", (2023, 4), (2025, 4), None, None, 8),
    ]
    piv = _read_cgi_trimestral()
    qmap = {(int(r.anio), int(r.trimestre)): r for r in piv.itertuples()}

    trim_rows = []
    for name, label, fuente, base_q, fin_q, base_anio, fin_anio, n in PERIODOS_TRIM:
        if base_q is None:
            b = serie[serie.anio == base_anio].iloc[0]
            f = serie[serie.anio == fin_anio].iloc[0]
            b_ar, b_nf, b_tot = b["AR"], b["no_formal"], b["total"]
            f_ar, f_nf, f_tot = f["AR"], f["no_formal"], f["total"]
        else:
            b, f = qmap[base_q], qmap[fin_q]
            b_ar, b_nf = b.AR, b.ANR + b.NA
            f_ar, f_nf = f.AR, f.ANR + f.NA
            b_tot, f_tot = b.total, f.total
        trim_rows.append({
            "Presidencia": name,
            "Anios": label,
            "Trimestres": n,
            "Fuente del calculo": fuente,
            "Formales por trimestre (miles)": (f_ar - b_ar) / n,
            "No formales por trimestre (miles)": (f_nf - b_nf) / n,
            "Totales por trimestre (miles)": (f_tot - b_tot) / n,
        })
    trim = pd.DataFrame(trim_rows)
    trim.to_csv(OUT / "empleo_por_presidencia_por_trimestre.csv", index=False,
                sep=";", encoding="utf-8-sig")

    headers = ["Presidencia", "Trimestres", "Fuente del calculo",
               "Formales por trimestre", "No formales por trimestre",
               "Empleo Total por trimestre"]
    header_align = ["left", "center", "left", "right", "right", "right"]
    rows_html = []
    for i, (_, r) in enumerate(trim.iterrows()):
        bg = "#f5f6f7" if i % 2 else "#ffffff"
        rows_html.append(
            f'<tr style="background-color:{bg}">'
            f"<td style=\"color:#000;padding:4px 12px;border-bottom:1px solid #e3e6e8\">{r['Presidencia']}</td>"
            f"<td style=\"color:#000;padding:4px 12px;border-bottom:1px solid #e3e6e8;text-align:center\">{int(r['Trimestres'])}</td>"
            f"<td style=\"color:#000;padding:4px 12px;border-bottom:1px solid #e3e6e8\">{r['Fuente del calculo']}</td>"
            f"<td style=\"color:#000;padding:4px 12px;border-bottom:1px solid #e3e6e8;text-align:right\">{r['Formales por trimestre (miles)']:+,.0f}</td>"
            f"<td style=\"color:#000;padding:4px 12px;border-bottom:1px solid #e3e6e8;text-align:right\">{r['No formales por trimestre (miles)']:+,.0f}</td>"
            f"<td style=\"color:#000;padding:4px 12px;border-bottom:1px solid #e3e6e8;text-align:right;font-weight:bold\">{r['Totales por trimestre (miles)']:+,.0f}</td>"
            "</tr>")
    md_trim = [
        "## Empleo creado por presidencia, promedio por trimestre (miles de puestos)",
        "",
        "Promedio por trimestre = (nivel del ultimo trimestre del mandato - nivel del trimestre base) / trimestres del mandato.",
        "Se compara el mismo trimestre en ambos extremos (Q4 vs Q4) para no mezclar estacionalidad.",
        "Como el mandato de Milei (2023-2026) no termino, el total acumulado no es comparable: se compara el promedio por trimestre.",
        "Para Milei se usan 2024Q1-2025Q4 (8 trimestres completos; 2026 es 1T provisorio).",
        "",
        "<table>",
        "<thead>",
        '<tr style="background-color:#dce9f5">' +
        "".join(f'<th style="color:#000;padding:6px 12px;text-align:{a}">{h}</th>'
                for h, a in zip(headers, header_align)) +
        "</tr>",
        "</thead>",
        "<tbody>",
    ]
    md_trim += rows_html
    md_trim += [
        "</tbody>",
        "</table>",
        "",
        "Advertencia de cobertura: Kirchner, Macri, Fernandez y Milei se calculan con la CGI (economia entera).",
        "CFK se calcula con EPH urbano (estimacion propia); sus niveles no son comparables con los de la CGI.",
        "Kirchner y CFK: datos anuales; el promedio por trimestre es una aproximacion (creacion total / 4 por anio).",
        "Macri: el trimestre base es 2016Q1 (la serie trimestral de la CGI arranca ahi; 2015Q4 no esta publicado).",
    ]
    (OUT / "empleo_por_presidencia_por_trimestre.md").write_text(
        "\n".join(md_trim), encoding="utf-8")

    md_pres = [
        "## Empleo creado por presidencia (miles de puestos)",
        "",
        "Creados = nivel del ultimo anio del mandato - nivel del anio base, dentro de la misma fuente.",
        "Para Milei (mandato en curso) se usa 2025 como ultimo anio completo (2026 es 1T provisorio).",
        "",
        "| Presidencia | Anios | Fuente del calculo | Creados formales | Creados no formales | Creados totales |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in pres.iterrows():
        md_pres.append(
            f"| {r['Presidencia']} | {r['Anios']} | {r['Fuente del calculo']} "
            f"| {fmt_thousands(r['Creados formales (miles)'])} "
            f"| {fmt_thousands(r['Creados no formales (miles)'])} "
            f"| {fmt_thousands(r['Creados totales (miles)'])} |")
    md_pres += [
        "",
        "Advertencia de cobertura: Kirchner, Macri, Fernandez y Milei se calculan con la CGI (economia entera).",
        "CFK se calcula con EPH urbano (estimacion propia); sus niveles no son comparables con los de la CGI.",
    ]
    (OUT / "empleo_por_presidencia.md").write_text("\n".join(md_pres), encoding="utf-8")

    # ---------------- Grafico ----------------
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    pres_colors = {
        "Nestor Kirchner (2003-2007)": "#1f77b4",
        "Cristina F. de Kirchner (2007-2015)": "#2ca02c",
        "Mauricio Macri (2015-2019)": "#ff7f0e",
        "Alberto Fernandez (2019-2023)": "#9467bd",
        "Javier Milei (2023-2026)": "#d62728",
    }
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 9),
                                   gridspec_kw={"height_ratios": [3, 1.6]})

    x = serie["anio"].values
    width = 0.38
    eph_mask = serie["fuente"].str.startswith("EPH")
    plot_ok = ~serie["anio"].isin({2008, 2016})  # deltas que cruzan fuentes no se grafican

    for i, r in serie.iterrows():
        if not plot_ok[i]:
            continue
        hatch = "//" if eph_mask[i] else ""
        ax1.bar(x[i] - width / 2, r["d_AR"], width, color="#1a7f37",
                edgecolor="black" if eph_mask[i] else "none", hatch=hatch, linewidth=0.5)
        ax1.bar(x[i] + width / 2, r["d_no_formal"], width, color="#b51d09",
                edgecolor="black" if eph_mask[i] else "none", hatch=hatch, linewidth=0.5)
    # anios que cruzan fuentes: se anotan, no se grafican
    for i, r in serie.iterrows():
        if not plot_ok[i]:
            ax1.annotate(f"{r['d_AR']:+,.0f}\n{r['d_no_formal']:+,.0f}",
                         (x[i], 0), xytext=(x[i], 300), ha="center", fontsize=7,
                         color="#555555", fontweight="bold",
                         arrowprops=dict(arrowstyle="->", color="#555555", lw=0.7))
    ax1.axhline(0, color="black", linewidth=0.8)
    ax1.set_ylabel("Puestos creados (miles)")
    ax1.set_title("Empleo creado por anio en Argentina (2003-2026), segun presidencia")
    from matplotlib.patches import Patch
    handles = [Patch(facecolor="#1a7f37", label="Formales (registrados)"),
               Patch(facecolor="#b51d09", label="No formales (no registrados + no asalariados)"),
               Patch(facecolor="white", edgecolor="black", hatch="//",
                     label="EPH urbano (relleno 2008-2015)")]
    ax1.legend(handles=handles, loc="lower right", fontsize=7.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels([str(int(v)) for v in x], rotation=0, fontsize=8)
    y_lo, y_hi = ax1.get_ylim()
    ax1.text(2008, y_hi * 0.92, "2008 y 2016: variaciones que cruzan\nfuentes (no graficadas)",
             fontsize=6.5, ha="center", color="#555555")

    for name, rng in PRESIDENCIAS.items():
        yrs = [y for y in rng if y in serie.anio.values]
        if not yrs:
            continue
        ax1.axvspan(min(yrs) - 0.5, max(yrs) + 0.5, color=pres_colors[name],
                    alpha=0.12, zorder=0)
        ax1.text(np.mean(yrs), y_hi * 0.985, name.split(" (")[0],
                 ha="center", fontsize=7.5, color=pres_colors[name], fontweight="bold")

    pres_short = [r["Presidencia"].split(" (")[0] for r in pres_rows]
    pform = pres["Creados formales (miles)"].values
    pinf = pres["Creados no formales (miles)"].values
    px = np.arange(len(pres_rows))
    ax2.bar(px - width / 2, pform, width, label="Formales", color="#1a7f37")
    ax2.bar(px + width / 2, pinf, width, label="No formales", color="#b51d09")
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.set_xticks(px)
    ax2.set_xticklabels(pres_short, fontsize=7.5)
    ax2.set_ylabel("Puestos creados (miles)")
    ax2.set_title("Empleo creado por presidencia (nivel fin de mandato - nivel base, misma fuente)")
    ax2.legend(fontsize=8)
    for i in range(len(pres_rows)):
        for v, off in ((pform[i], 30), (pinf[i], -60)):
            ax2.text(px[i] + (0 if off == 30 else width / 2), v + off,
                     f"{v:+,.0f}", ha="center", fontsize=7.5)

    fig.text(0.01, 0.01,
             "Fuente: INDEC - Cuenta de generacion del ingreso e insumo de mano de obra "
             "(base 1993: 2002-2007; base 2004: 2016-2026) y EPH (2008-2015, relleno). "
             "Sombreado: presidencia. Barras rayadas: estimacion EPH.",
             fontsize=7)
    fig.tight_layout(rect=[0, 0.03, 1, 1])
    fig.savefig(OUT / "plot_empleo_creado.png", dpi=150, bbox_inches="tight")
    print("Outputs escritos en", OUT)


if __name__ == "__main__":
    main()