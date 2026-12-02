#!/usr/bin/env python3
"""
Pipeline de la tasa de ganancia de las grandes potencias (reconstrucción).

Capas:
  A  Penn World Table 11.0     (economía total, 1950-2023, tasa neta)
  B  EU KLEMS & INTANProd 2025 (sectores, 1995-2021, tasa bruta y neta)
  C  WIOD Socio-Economic Accounts 2016 (sectores, 2000-2014, tasa bruta)

Uso:
  python pipeline_tasa_ganancia.py --entrada CARPETA_CON_ARCHIVOS --salida CARPETA
Archivos esperados en --entrada: pwt110.xlsx, national_accounts.csv,
capital_accounts.csv, Socio_Economic_Accounts.xlsx

Supuestos propios (no son datos de las fuentes):
  - Depreciación implícita en KLEMS: delta = (Kq[t-1] + Iq[t] - Kq[t]) / Kq[t-1],
    acotada a [0, DELTA_MAX].
  - Salario de autónomos en KLEMS: se les imputa el salario medio de los
    asalariados de su rama: W = COMP * EMP / EMPE.
  - Agrupación sectorial (criterio de los autores).
Las tasas de grupo se calculan SUMANDO magnitudes y dividiendo después.
"""
import argparse
import os
import numpy as np
import pandas as pd

DELTA_MAX = 0.5

PWT_PAISES = {"USA": "EE.UU.", "DEU": "Alemania", "JPN": "Japón",
              "GBR": "Reino Unido", "FRA": "Francia", "CHN": "China"}
PERIODOS = [("1950-73", 1950, 1973), ("1974-82", 1974, 1982),
            ("1983-2007", 1983, 2007), ("2008-23", 2008, 2023)]

KLEMS_PAISES = {"US": "EE.UU.", "JP": "Japón", "DE": "Alemania", "UK": "Reino Unido",
                "FR": "Francia", "IT": "Italia", "ES": "España"}

# Ramas NACE Rev. 2 sin solapamiento -> grupo
GRUPOS_NACE = {
    "Primario y energía": ["A", "B", "D-E"],
    "Manufactura": ["C"],
    "Construcción": ["F"],
    "Servicios de mercado": ["G", "H", "I", "J", "M-N", "R-S"],
    "Finanzas": ["K"],
    "Inmobiliario": ["L"],
    "Gobierno y social": ["O", "P", "Q"],
}
PRODUCTIVO = ["Primario y energía", "Manufactura", "Construcción", "Servicios de mercado"]

# WIOD: la primera letra del código ISIC Rev. 4 define el grupo
WIOD_LETRA = {"A": "Primario y energía", "B": "Primario y energía", "D": "Primario y energía",
              "E": "Primario y energía", "C": "Manufactura", "F": "Construcción",
              "G": "Servicios de mercado", "H": "Servicios de mercado",
              "I": "Servicios de mercado", "J": "Servicios de mercado",
              "M": "Servicios de mercado", "N": "Servicios de mercado",
              "R": "Servicios de mercado", "S": "Servicios de mercado",
              "K": "Finanzas", "L": "Inmobiliario",
              "O": "Gobierno y social", "P": "Gobierno y social", "Q": "Gobierno y social"}
WIOD_PAISES = {"CHN": "China", "USA": "EE.UU.", "JPN": "Japón", "DEU": "Alemania",
               "GBR": "Reino Unido", "FRA": "Francia"}


# ----------------------------------------------------------------- Capa A
def capa_pwt(ruta):
    cols = ["countrycode", "year", "rgdpna", "rnna", "delta", "labsh"]
    d = pd.read_excel(ruta, sheet_name="Data", usecols=cols)
    d = d[d.countrycode.isin(PWT_PAISES)].dropna().copy()  # años con faltantes fuera
    d["Y"], d["K"] = d.rgdpna, d.rnna
    d["D"] = d.delta * d.K
    d["W"] = d.labsh * d.Y
    d["Pi"] = d.Y - d.D - d.W
    d["r_neta"] = d.Pi / d.K
    d["particip_ganancia"] = d.Pi / (d.Y - d.D)
    d["producto_capital"] = (d.Y - d.D) / d.K
    d["pais"] = d.countrycode.map(PWT_PAISES)
    d = d.sort_values(["countrycode", "year"])
    for c in ["r_neta", "particip_ganancia", "producto_capital"]:   # media móvil centrada de 3 años
        d[c + "_mm3"] = d.groupby("countrycode")[c].transform(
            lambda s: s.rolling(3, center=True, min_periods=3).mean())
    series = d[["countrycode", "pais", "year", "Y", "K", "D", "W", "Pi", "r_neta",
                "particip_ganancia", "producto_capital", "r_neta_mm3",
                "particip_ganancia_mm3", "producto_capital_mm3"]]
    filas = []
    for nombre, a, b in PERIODOS:
        s = d[(d.year >= a) & (d.year <= b)].groupby("pais")[
            ["r_neta", "particip_ganancia", "producto_capital"]].mean() * 100
        s.insert(0, "periodo", nombre)
        filas.append(s.reset_index())
    periodos = pd.concat(filas)
    return series, periodos


# ----------------------------------------------------------------- Capa B
def _hojas(codigos_grupo, presentes):
    """Elige ramas sin solapamiento; si falta el agregado (p. ej. D-E o O-Q) usa sus partes."""
    sust = {"D-E": ["D", "E"], "M-N": ["M", "N"], "R-S": ["R", "S"]}
    out = []
    for c in codigos_grupo:
        if c in presentes:
            out.append(c)
        elif c in sust:
            out += [x for x in sust[c] if x in presentes]
    return out


def capa_klems(ruta_na, ruta_cap, delta_max=DELTA_MAX, imputar=True):
    na = pd.read_csv(ruta_na, low_memory=False,
                     usecols=["nace_r2_code", "geo_code", "year", "COMP", "EMP", "EMPE", "VA_CP"])
    cap = pd.read_csv(ruta_cap, low_memory=False,
                      usecols=["nace_r2_code", "geo_code", "year", "K_GFCF", "Kq_GFCF", "Iq_GFCF"])
    df = na.merge(cap, on=["nace_r2_code", "geo_code", "year"], how="inner")
    df = df[df.geo_code.isin(KLEMS_PAISES)].sort_values(["geo_code", "nace_r2_code", "year"]).copy()

    # depreciación implícita (el primer año de cada serie queda sin estimar)
    kq_prev = df.groupby(["geo_code", "nace_r2_code"]).Kq_GFCF.shift(1)
    delta = (kq_prev + df.Iq_GFCF - df.Kq_GFCF) / kq_prev
    df["delta"] = delta.replace([np.inf, -np.inf], np.nan).clip(0, delta_max)
    df["K"] = df.K_GFCF
    df["D"] = df.delta * df.K

    # masa salarial: salario medio de asalariados aplicado a todos los ocupados
    if imputar:
        factor = (df.EMP / df.EMPE).where(df.EMPE > 0, 1.0)
        df["W"] = df.COMP * factor
    else:
        df["W"] = df.COMP
    df["VA"] = df.VA_CP
    df["CAP"] = df.VA - df.W
    df = df.dropna(subset=["VA", "W", "K", "D"])

    filas = []
    for geo, g in df.groupby("geo_code"):
        presentes = set(g.nace_r2_code)
        for grupo, cods in GRUPOS_NACE.items():
            ramas = _hojas(cods, presentes)
            s = g[g.nace_r2_code.isin(ramas)].groupby("year")[["CAP", "D", "K", "VA", "W"]].sum()
            s["pais"], s["grupo"] = KLEMS_PAISES[geo], grupo
            filas.append(s.reset_index())
    gr = pd.concat(filas)

    def agregar(sub, nombre):
        s = sub.groupby(["pais", "year"])[["CAP", "D", "K", "VA", "W"]].sum().reset_index()
        s["grupo"] = nombre
        return s
    productivo = agregar(gr[gr.grupo.isin(PRODUCTIVO)], "Sector productivo")
    total = agregar(gr, "Economía total")
    gr = pd.concat([gr, productivo, total], ignore_index=True)

    gr["r_bruta"] = gr.CAP / gr.K
    gr["r_neta"] = (gr.CAP - gr.D) / gr.K
    gr["particip_ganancia"] = (gr.CAP - gr.D) / (gr.VA - gr.D)
    gr["producto_capital"] = (gr.VA - gr.D) / gr.K
    return gr.sort_values(["pais", "grupo", "year"]).reset_index(drop=True)


# ----------------------------------------------------------------- Capa C
def capa_wiod(ruta):
    x = pd.read_excel(ruta, sheet_name="DATA")
    x = x[x.country.isin(WIOD_PAISES) & x.variable.isin(["CAP", "K", "VA"])].copy()
    x["grupo"] = x.code.astype(str).str[0].map(WIOD_LETRA)
    x = x.dropna(subset=["grupo"])
    años = [c for c in x.columns if isinstance(c, (int, np.integer))]
    largo = x.melt(id_vars=["country", "variable", "grupo", "code"], value_vars=años,
                   var_name="year", value_name="v")
    s = (largo.groupby(["country", "grupo", "year", "variable"]).v.sum()
         .unstack("variable").reset_index())
    s["pais"] = s.country.map(WIOD_PAISES)
    prod = s[s.grupo.isin(PRODUCTIVO)].groupby(["country", "pais", "year"])[
        ["CAP", "K", "VA"]].sum().reset_index()
    prod["grupo"] = "Sector productivo"
    s = pd.concat([s, prod], ignore_index=True)
    s["r_bruta"] = s.CAP / s.K
    s["particip_ganancia"] = s.CAP / s.VA
    s["capital_producto"] = s.K / s.VA
    return s.sort_values(["pais", "grupo", "year"]).reset_index(drop=True)


# ------------------------------------------------------------- Contrastes
def contraste_pwt_klems(pwt, klems):
    a = pwt.set_index(["pais", "year"]).r_neta
    b = klems[klems.grupo == "Economía total"].set_index(["pais", "year"]).r_neta
    filas = []
    for pais in sorted(set(a.index.get_level_values(0)) & set(b.index.get_level_values(0))):
        x, y = a[pais], b[pais]
        años = x.index.intersection(y.index)
        x, y = x[años], y[años]
        fila = {"pais": pais, "años_solapados": len(años),
                "corr_niveles": x.corr(y), "corr_diferencias": x.diff().corr(y.diff())}
        if 1996 in años and 2019 in años:
            fila["cambio_1996_2019_PWT_pp"] = (x[2019] - x[1996]) * 100
            fila["cambio_1996_2019_KLEMS_pp"] = (y[2019] - y[1996]) * 100
        filas.append(fila)
    return pd.DataFrame(filas)


def contraste_wiod_klems(wiod, klems):
    a = wiod[wiod.grupo == "Sector productivo"].set_index(["pais", "year"]).r_bruta
    b = klems[klems.grupo == "Sector productivo"].set_index(["pais", "year"]).r_bruta
    filas = []
    for pais in sorted(set(a.index.get_level_values(0)) & set(b.index.get_level_values(0))):
        años = a[pais].index.intersection(b[pais].index)
        x, y = a[pais][años], b[pais][años]
        filas.append({"pais": pais, "años": f"{años.min()}-{años.max()}",
                      "corr_niveles": x.corr(y), "corr_diferencias": x.diff().corr(y.diff()),
                      "nivel_medio_WIOD": x.mean() * 100, "nivel_medio_KLEMS": y.mean() * 100})
    return pd.DataFrame(filas)


def sensibilidad(ruta_na, ruta_cap):
    """Tasa neta del sector productivo 1995-99 vs 2015-19 bajo supuestos alternativos."""
    filas = []
    for dmax in (0.2, 0.35, 0.5, 1.0):
        for imp in (True, False):
            k = capa_klems(ruta_na, ruta_cap, delta_max=dmax, imputar=imp)
            p = k[k.grupo == "Sector productivo"]
            for pais, g in p.groupby("pais"):
                a = g[(g.year >= 1995) & (g.year <= 1999)].r_neta.mean() * 100
                b = g[(g.year >= 2015) & (g.year <= 2019)].r_neta.mean() * 100
                filas.append({"delta_max": dmax, "imputa_autonomos": imp, "pais": pais,
                              "1995-99": a, "2015-19": b, "cambio_pp": b - a})
    return pd.DataFrame(filas)


NOTAS = [
    "Fuentes: PWT 11.0 (GGDC); EU KLEMS & INTANProd 2025; WIOD Socio-Economic Accounts 2016.",
    "PWT: precios constantes nacionales; comparar tendencias, no niveles. r = Pi/K, Pi = Y - delta*K - labsh*Y.",
    "KLEMS: depreciación implícita y salario imputado a autónomos son estimaciones propias; "
    "no son datos de la fuente. delta acotada a [0, 0,5].",
    "KLEMS: las tasas de grupo suman magnitudes (CAP, D, K, VA, W) y dividen después.",
    "WIOD: solo hay excedente bruto, por lo que la tasa es bruta y no comparable en nivel con la neta de PWT.",
    "Finanzas: niveles poco confiables en varias series (tasas muy superiores al 100 %); no usar para conclusiones.",
    "Sector productivo = primario y energía + manufactura + construcción + servicios de mercado (criterio propio).",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="/mnt/user-data/uploads")
    ap.add_argument("--salida", default="/mnt/user-data/outputs")
    ap.add_argument("--sin-sensibilidad", action="store_true", help="omite el análisis de sensibilidad (más rápido)")
    a = ap.parse_args()
    p = lambda f: os.path.join(a.entrada, f)

    print("Capa A: PWT ...")
    pwt, periodos = capa_pwt(p("pwt110.xlsx"))
    print("Capa B: EU KLEMS ...")
    klems = capa_klems(p("national_accounts.csv"), p("capital_accounts.csv"))
    print("Capa C: WIOD ...")
    wiod = capa_wiod(p("Socio_Economic_Accounts.xlsx"))
    print("Contrastes ...")
    c1, c2 = contraste_pwt_klems(pwt, klems), contraste_wiod_klems(wiod, klems)

    os.makedirs(a.salida, exist_ok=True)
    ruta = os.path.join(a.salida, "resultados_pipeline.xlsx")
    with pd.ExcelWriter(ruta) as w:
        pwt.to_excel(w, sheet_name="A_PWT_series", index=False)
        periodos.round(2).to_excel(w, sheet_name="A_PWT_periodos", index=False)
        klems.to_excel(w, sheet_name="B_KLEMS_grupos", index=False)
        wiod.to_excel(w, sheet_name="C_WIOD_grupos", index=False)
        c1.to_excel(w, sheet_name="Contraste_PWT_KLEMS", index=False)
        c2.to_excel(w, sheet_name="Contraste_WIOD_KLEMS", index=False)
        if not a.sin_sensibilidad:
            print("Sensibilidad (8 corridas de KLEMS) ...")
            sensibilidad(p("national_accounts.csv"), p("capital_accounts.csv")).to_excel(w, sheet_name="Sensibilidad_KLEMS", index=False)
        pd.DataFrame({"Nota": NOTAS}).to_excel(w, sheet_name="Notas", index=False)
    print("Listo:", ruta)


if __name__ == "__main__":
    main()
