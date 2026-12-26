"""Resolución completa del caso maestro continuo (MA2001B): Fase 2 (LP) y Fase 3 (MIP + NetworkX)."""

from __future__ import annotations

import importlib.metadata as importlib_metadata
import json
from mxopt.datamexico import sync_dataset_manifest
from mxopt.network import haversine_km as distancia_haversine_km
from mxopt.reporting import apply_publication_style, export_booktabs_table
from mxopt.solvers import verify_solver_agreement
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import pyomo.environ as pyo
from ortools.linear_solver import pywraplp
from scipy.optimize import linprog

PROGRAMAS: tuple[str, ...] = ("Microcreditos", "Capacitacion", "Digitalizacion")
PESOS_PROGRAMA: dict[str, float] = {
    "Microcreditos": 1.15,
    "Capacitacion": 1.05,
    "Digitalizacion": 1.25,
}


def obtener_rutas() -> dict[str, Path]:
    """Devuelve las rutas relativas portables del proyecto."""
    raiz = Path(__file__).resolve().parent.parent
    return {
        "raiz": raiz,
        "datos": raiz / "datos",
        "figuras": raiz / "figuras",
        "tablas": raiz / "tablas",
    }


def preparar_datos(rutas: dict[str, Path]) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Carga instantáneas portables, calcula estadísticas de remesas y matriz de distancias."""
    manifiesto = rutas["datos"] / "datasets.json"
    if manifiesto.exists():
        sync_dataset_manifest(manifiesto, target_dir=rutas["datos"])
    rem_raw = pd.read_csv(rutas["datos"] / "remesas_cdmx_2026-12.csv", encoding="utf-8")
    par = pd.read_csv(rutas["datos"] / "parametros_alcaldias_cdmx.csv", encoding="utf-8")

    validos = rem_raw[rem_raw["clave_alcaldia"].between(9002, 9017)].copy()
    no_inf = rem_raw[rem_raw["clave_alcaldia"] == 9999].copy()

    trimestres = sorted(validos["trimestre"].unique())
    ultimos_4 = trimestres[-4:]
    previos_4 = trimestres[-8:-4]
    ultimos_8 = trimestres[-8:]

    r_4q = (
        validos[validos["trimestre"].isin(ultimos_4)]
        .groupby("clave_alcaldia")["remesas_musd"]
        .sum()
        .rename("remesas_4q_musd")
    )
    r_prev = (
        validos[validos["trimestre"].isin(previos_4)]
        .groupby("clave_alcaldia")["remesas_musd"]
        .sum()
        .rename("remesas_prev4q_musd")
    )
    r_cv = (
        validos[validos["trimestre"].isin(ultimos_8)]
        .groupby("clave_alcaldia")["remesas_musd"]
        .agg(lambda s: float(s.std(ddof=1) / s.mean()) if s.mean() > 0 else 0.0)
        .rename("cv_8q")
    )

    df = par.merge(r_4q, on="clave_alcaldia").merge(r_prev, on="clave_alcaldia").merge(r_cv, on="clave_alcaldia")
    df["crecimiento_anual_pct"] = 100.0 * (df["remesas_4q_musd"] - df["remesas_prev4q_musd"]) / df["remesas_prev4q_musd"]
    df["participacion_cdmx_pct"] = 100.0 * df["remesas_4q_musd"] / df["remesas_4q_musd"].sum()
    df["capacidad_absorcion_mdp"] = np.clip(0.08 * df["remesas_4q_musd"], 10.0, 28.0).round(4)

    r_norm = df["remesas_4q_musd"] / df["remesas_4q_musd"].max()
    df["peso_base_territorial"] = (0.60 * df["indice_rezago_inclusion"] + 0.40 * r_norm).round(6)
    df = df.sort_values("clave_alcaldia").reset_index(drop=True)

    meta = {
        "primer_trimestre": trimestres[0],
        "ultimo_trimestre": trimestres[-1],
        "ventana_4q": ultimos_4,
        "total_cdmx_4q_musd": round(float(df["remesas_4q_musd"].sum()), 4),
        "no_informado_pct": round(
            100.0 * float(no_inf["remesas_usd"].sum()) / float(rem_raw["remesas_usd"].sum()), 4
        ),
        "registros_validos": int(len(validos)),
        "registros_no_informado": int(len(no_inf)),
    }
    return df, validos, meta


def calcular_matriz_distancias(df: pd.DataFrame) -> np.ndarray:
    """Construye la matriz simétrica de distancias en kilómetros entre alcaldías."""
    n = len(df)
    dist = np.zeros((n, n), dtype=float)
    for i in range(n):
        for j in range(n):
            dist[i, j] = distancia_haversine_km(
                float(df.loc[i, "latitud"]),
                float(df.loc[i, "longitud"]),
                float(df.loc[j, "latitud"]),
                float(df.loc[j, "longitud"]),
            )
    return dist


def construir_pesos_lp(df: pd.DataFrame) -> np.ndarray:
    """Calcula la matriz de beneficios marginales w_{i,k}."""
    n = len(df)
    w = np.zeros((n, len(PROGRAMAS)), dtype=float)
    for i in range(n):
        base = float(df.loc[i, "peso_base_territorial"])
        perif_bonus = 0.08 if int(df.loc[i, "es_periferica"]) == 1 else 0.0
        for k_idx, prog in enumerate(PROGRAMAS):
            w[i, k_idx] = round((base + perif_bonus) * PESOS_PROGRAMA[prog], 6)
    return w


def resolver_lp_scipy(
    df: pd.DataFrame,
    w: np.ndarray,
    presupuesto: float = 120.0,
    piso_periferico_frac: float = 0.55,
) -> dict[str, Any]:
    """Resuelve el modelo lineal base con SciPy (HiGHS) y extrae variables duales."""
    n = len(df)
    m = len(PROGRAMAS)
    num_vars = n * m
    c = -w.reshape(num_vars)

    a_ub: list[np.ndarray] = []
    b_ub: list[float] = []
    nombres_rest: list[str] = []

    # 1. Techo presupuestal global
    fila_pres = np.ones(num_vars)
    a_ub.append(fila_pres)
    b_ub.append(presupuesto)
    nombres_rest.append("Presupuesto_global")

    # 2. Capacidad de absorción por alcaldía
    for i in range(n):
        fila = np.zeros(num_vars)
        fila[i * m : (i + 1) * m] = 1.0
        a_ub.append(fila)
        b_ub.append(float(df.loc[i, "capacidad_absorcion_mdp"]))
        nombres_rest.append(f"Absorcion_{df.loc[i, 'alcaldia']}")

    # 3. Pisos mínimos por alcaldía (<= negativo)
    for i in range(n):
        fila = np.zeros(num_vars)
        fila[i * m : (i + 1) * m] = -1.0
        a_ub.append(fila)
        b_ub.append(-float(df.loc[i, "demanda_minima_mdp"]))
        nombres_rest.append(f"Piso_{df.loc[i, 'alcaldia']}")

    # 4. Piso periférico (>= 55 % del presupuesto asignado)
    fila_perif = np.zeros(num_vars)
    for i in range(n):
        val = piso_periferico_frac - (1.0 if int(df.loc[i, "es_periferica"]) == 1 else 0.0)
        fila_perif[i * m : (i + 1) * m] = val
    a_ub.append(fila_perif)
    b_ub.append(0.0)
    nombres_rest.append("Equidad_periferica")

    # 5. Balance programático (20 % a 50 % del presupuesto asignado)
    for k in range(m):
        fila_min = np.full(num_vars, 0.20)
        fila_min[k::m] -= 1.0
        a_ub.append(fila_min)
        b_ub.append(0.0)
        nombres_rest.append(f"Prog_min_{PROGRAMAS[k]}")

        fila_max = np.full(num_vars, -0.50)
        fila_max[k::m] += 1.0
        a_ub.append(fila_max)
        b_ub.append(0.0)
        nombres_rest.append(f"Prog_max_{PROGRAMAS[k]}")

    res = linprog(c=c, A_ub=np.vstack(a_ub), b_ub=np.array(b_ub), bounds=(0, None), method="highs")
    if not res.success:
        raise RuntimeError(f"Fallo SciPy LP: {res.message}")

    x = res.x.reshape((n, m))
    duales = -res.ineqlin.marginals
    marg_x = res.lower.marginals.reshape((n, m))

    precios_sombra = [
        {
            "restriccion": nombres_rest[idx],
            "precio_sombra": round(float(duales[idx]), 6),
            "holgura": round(float(res.ineqlin.residual[idx]), 6),
        }
        for idx in range(len(nombres_rest))
        if abs(float(duales[idx])) > 1e-6 or abs(float(res.ineqlin.residual[idx])) < 1e-5
    ]

    return {
        "objetivo": float(-res.fun),
        "x": x,
        "precios_sombra": precios_sombra,
        "costos_reducidos": marg_x,
    }


def resolver_lp_pyomo(
    df: pd.DataFrame,
    w: np.ndarray,
    presupuesto: float = 120.0,
    piso_periferico_frac: float = 0.55,
) -> float:
    """Resuelve el modelo lineal base con Pyomo y HiGHS para verificación cruzada."""
    n = len(df)
    m = pyo.ConcreteModel()
    m.I = pyo.RangeSet(0, n - 1)
    m.K = pyo.RangeSet(0, len(PROGRAMAS) - 1)
    m.x = pyo.Var(m.I, m.K, domain=pyo.NonNegativeReals)

    m.obj = pyo.Objective(
        expr=sum(float(w[i, k]) * m.x[i, k] for i in m.I for k in m.K),
        sense=pyo.maximize,
    )
    m.c_pres = pyo.Constraint(expr=sum(m.x[i, k] for i in m.I for k in m.K) <= presupuesto)
    m.c_abs = pyo.Constraint(m.I, rule=lambda mod, i: sum(mod.x[i, k] for k in mod.K) <= float(df.loc[i, "capacidad_absorcion_mdp"]))
    m.c_piso = pyo.Constraint(m.I, rule=lambda mod, i: sum(mod.x[i, k] for k in mod.K) >= float(df.loc[i, "demanda_minima_mdp"]))
    total_expr = sum(m.x[i, k] for i in m.I for k in m.K)
    perif_expr = sum(m.x[i, k] for i in m.I if int(df.loc[i, "es_periferica"]) == 1 for k in m.K)
    m.c_perif = pyo.Constraint(expr=perif_expr >= piso_periferico_frac * total_expr)
    m.c_pmin = pyo.Constraint(m.K, rule=lambda mod, k: sum(mod.x[i, k] for i in mod.I) >= 0.20 * total_expr)
    m.c_pmax = pyo.Constraint(m.K, rule=lambda mod, k: sum(mod.x[i, k] for i in mod.I) <= 0.50 * total_expr)

    solver = pyo.SolverFactory("appsi_highs")
    res = solver.solve(m)
    if res.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise RuntimeError("Pyomo LP no alcanzó optimalidad.")
    return float(pyo.value(m.obj))


def resolver_lp_ortools(
    df: pd.DataFrame,
    w: np.ndarray,
    presupuesto: float = 120.0,
    piso_periferico_frac: float = 0.55,
) -> float:
    """Resuelve el modelo lineal base con Google OR-Tools (GLOP) para verificación cruzada."""
    n = len(df)
    m = len(PROGRAMAS)
    solver = pywraplp.Solver.CreateSolver("GLOP")
    x = [[solver.NumVar(0.0, solver.infinity(), f"x_{i}_{k}") for k in range(m)] for i in range(n)]

    obj = solver.Objective()
    for i in range(n):
        for k in range(m):
            obj.SetCoefficient(x[i][k], float(w[i, k]))
    obj.SetMaximization()

    solver.Add(sum(x[i][k] for i in range(n) for k in range(m)) <= presupuesto)
    for i in range(n):
        solver.Add(sum(x[i][k] for k in range(m)) <= float(df.loc[i, "capacidad_absorcion_mdp"]))
        solver.Add(sum(x[i][k] for k in range(m)) >= float(df.loc[i, "demanda_minima_mdp"]))

    total_expr = sum(x[i][k] for i in range(n) for k in range(m))
    perif_expr = sum(x[i][k] for i in range(n) if int(df.loc[i, "es_periferica"]) == 1 for k in range(m))
    solver.Add(perif_expr >= piso_periferico_frac * total_expr)
    for k in range(m):
        solver.Add(sum(x[i][k] for i in range(n)) >= 0.20 * total_expr)
        solver.Add(sum(x[i][k] for i in range(n)) <= 0.50 * total_expr)

    status = solver.Solve()
    if status != pywraplp.Solver.OPTIMAL:
        raise RuntimeError("OR-Tools LP no alcanzó optimalidad.")
    return float(solver.Objective().Value())


def construir_grafo_cobertura(df: pd.DataFrame, dist: np.ndarray, d_max_km: float) -> nx.DiGraph:
    """Construye el grafo dirigido de cobertura territorial en NetworkX."""
    g = nx.DiGraph()
    n = len(df)
    for i in range(n):
        g.add_node(
            i,
            alcaldia=str(df.loc[i, "alcaldia"]),
            lat=float(df.loc[i, "latitud"]),
            lon=float(df.loc[i, "longitud"]),
            capacidad=float(df.loc[i, "capacidad_centro_mdp"]),
            costo_fijo=float(df.loc[i, "costo_fijo_centro_mdp"]),
        )
    for i in range(n):
        for j in range(n):
            if dist[i, j] <= d_max_km:
                costo_op = float(df.loc[j, "costo_unitario_operacion"]) + 0.012 * float(dist[i, j])
                g.add_edge(i, j, distancia_km=float(dist[i, j]), costo_op=round(costo_op, 6))
    return g


def resolver_mip_pyomo(
    df: pd.DataFrame,
    w: np.ndarray,
    g: nx.DiGraph,
    presupuesto_op: float = 120.0,
    presupuesto_infra: float = 42.0,
    piso_periferico_frac: float = 0.55,
    lote_min: float = 1.5,
    es_relajacion: bool = False,
    abs_caps_override: np.ndarray | None = None,
) -> dict[str, Any]:
    """Resuelve el modelo discreto y de redes (o su relajación lineal) con Pyomo y HiGHS."""
    n = len(df)
    m_prog = len(PROGRAMAS)
    abs_caps = abs_caps_override if abs_caps_override is not None else df["capacidad_absorcion_mdp"].to_numpy()
    arcos = list(g.edges())

    mod = pyo.ConcreteModel()
    mod.I = pyo.RangeSet(0, n - 1)
    mod.K = pyo.RangeSet(0, m_prog - 1)
    mod.A = pyo.Set(initialize=arcos, dimen=2)

    dom_bin = pyo.UnitInterval if es_relajacion else pyo.Binary
    mod.x = pyo.Var(mod.I, mod.K, domain=pyo.NonNegativeReals)
    mod.f = pyo.Var(mod.A, domain=pyo.NonNegativeReals)
    mod.z = pyo.Var(mod.I, domain=dom_bin)
    mod.y = pyo.Var(mod.I, mod.K, domain=dom_bin)

    mod.obj = pyo.Objective(
        expr=sum(float(w[i, k]) * mod.x[i, k] for i in mod.I for k in mod.K)
        - 0.015 * sum(float(g[i][j]["distancia_km"]) * mod.f[i, j] for (i, j) in mod.A),
        sense=pyo.maximize,
    )

    mod.c_infra = pyo.Constraint(expr=sum(float(df.loc[j, "costo_fijo_centro_mdp"]) * mod.z[j] for j in mod.I) <= presupuesto_infra)
    mod.c_pres = pyo.Constraint(
        expr=sum(mod.x[i, k] for i in mod.I for k in mod.K)
        + sum(float(g[i][j]["costo_op"]) * mod.f[i, j] for (i, j) in mod.A)
        <= presupuesto_op
    )

    mod.c_balance_flujo = pyo.Constraint(
        mod.I,
        rule=lambda m, i: sum(m.f[i, j] for j in m.I if (i, j) in arcos) == sum(m.x[i, k] for k in m.K),
    )
    mod.c_cap_centro = pyo.Constraint(
        mod.I,
        rule=lambda m, j: sum(m.f[i, j] for i in m.I if (i, j) in arcos)
        <= float(df.loc[j, "capacidad_centro_mdp"]) * m.z[j],
    )
    mod.c_lote_min = pyo.Constraint(mod.I, mod.K, rule=lambda m, i, k: m.x[i, k] >= lote_min * m.y[i, k])
    mod.c_lote_max = pyo.Constraint(mod.I, mod.K, rule=lambda m, i, k: m.x[i, k] <= float(abs_caps[i]) * m.y[i, k])
    mod.c_abs = pyo.Constraint(mod.I, rule=lambda m, i: sum(m.x[i, k] for k in m.K) <= float(abs_caps[i]))
    mod.c_piso = pyo.Constraint(mod.I, rule=lambda m, i: sum(m.x[i, k] for k in m.K) >= float(df.loc[i, "demanda_minima_mdp"]))

    total_expr = sum(mod.x[i, k] for i in mod.I for k in mod.K)
    perif_expr = sum(mod.x[i, k] for i in mod.I if int(df.loc[i, "es_periferica"]) == 1 for k in mod.K)
    mod.c_perif = pyo.Constraint(expr=perif_expr >= piso_periferico_frac * total_expr)
    mod.c_pmin = pyo.Constraint(mod.K, rule=lambda m, k: sum(m.x[i, k] for i in mod.I) >= 0.20 * total_expr)
    mod.c_pmax = pyo.Constraint(mod.K, rule=lambda m, k: sum(m.x[i, k] for i in mod.I) <= 0.50 * total_expr)

    solver = pyo.SolverFactory("appsi_highs")
    res = solver.solve(mod)
    if res.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise RuntimeError(f"Pyomo MIP no alcanzó optimalidad (relajación={es_relajacion}).")

    x_val = np.array([[float(pyo.value(mod.x[i, k])) for k in mod.K] for i in mod.I])
    z_val = np.array([float(pyo.value(mod.z[j])) for j in mod.I])
    flujos = {(i, j): float(pyo.value(mod.f[i, j])) for (i, j) in arcos if float(pyo.value(mod.f[i, j])) > 1e-5}

    return {
        "objetivo": float(pyo.value(mod.obj)),
        "x": x_val,
        "z": z_val,
        "flujos": flujos,
        "coinversion_total_mdp": float(x_val.sum()),
        "costo_fijo_total_mdp": float(sum(float(df.loc[j, "costo_fijo_centro_mdp"]) * z_val[j] for j in range(n))),
        "centros_abiertos": int(round(z_val.sum())),
    }


def resolver_mip_ortools(
    df: pd.DataFrame,
    w: np.ndarray,
    g: nx.DiGraph,
    presupuesto_op: float = 120.0,
    presupuesto_infra: float = 42.0,
    piso_periferico_frac: float = 0.55,
    lote_min: float = 1.5,
) -> float:
    """Verifica el modelo MIP en Google OR-Tools (SCIP)."""
    n = len(df)
    m_prog = len(PROGRAMAS)
    arcos = list(g.edges())
    solver = pywraplp.Solver.CreateSolver("SCIP")

    x = [[solver.NumVar(0.0, solver.infinity(), f"x_{i}_{k}") for k in range(m_prog)] for i in range(n)]
    f = {(i, j): solver.NumVar(0.0, solver.infinity(), f"f_{i}_{j}") for (i, j) in arcos}
    z = [solver.IntVar(0, 1, f"z_{j}") for j in range(n)]
    y = [[solver.IntVar(0, 1, f"y_{i}_{k}") for k in range(m_prog)] for i in range(n)]

    obj = solver.Objective()
    for i in range(n):
        for k in range(m_prog):
            obj.SetCoefficient(x[i][k], float(w[i, k]))
    for (i, j) in arcos:
        obj.SetCoefficient(f[(i, j)], -0.015 * float(g[i][j]["distancia_km"]))
    obj.SetMaximization()

    solver.Add(sum(float(df.loc[j, "costo_fijo_centro_mdp"]) * z[j] for j in range(n)) <= presupuesto_infra)
    solver.Add(
        sum(x[i][k] for i in range(n) for k in range(m_prog))
        + sum(float(g[i][j]["costo_op"]) * f[(i, j)] for (i, j) in arcos)
        <= presupuesto_op
    )
    for i in range(n):
        solver.Add(sum(f[(i, j)] for j in range(n) if (i, j) in f) == sum(x[i][k] for k in range(m_prog)))
        solver.Add(sum(x[i][k] for k in range(m_prog)) <= float(df.loc[i, "capacidad_absorcion_mdp"]))
        solver.Add(sum(x[i][k] for k in range(m_prog)) >= float(df.loc[i, "demanda_minima_mdp"]))
    for j in range(n):
        solver.Add(sum(f[(i, j)] for i in range(n) if (i, j) in f) <= float(df.loc[j, "capacidad_centro_mdp"]) * z[j])
    for i in range(n):
        for k in range(m_prog):
            solver.Add(x[i][k] >= lote_min * y[i][k])
            solver.Add(x[i][k] <= float(df.loc[i, "capacidad_absorcion_mdp"]) * y[i][k])

    total_expr = sum(x[i][k] for i in range(n) for k in range(m_prog))
    perif_expr = sum(x[i][k] for i in range(n) if int(df.loc[i, "es_periferica"]) == 1 for k in range(m_prog))
    solver.Add(perif_expr >= piso_periferico_frac * total_expr)
    for k in range(m_prog):
        solver.Add(sum(x[i][k] for i in range(n)) >= 0.20 * total_expr)
        solver.Add(sum(x[i][k] for i in range(n)) <= 0.50 * total_expr)

    status = solver.Solve()
    if status != pywraplp.Solver.OPTIMAL:
        raise RuntimeError("OR-Tools MIP no alcanzó optimalidad.")
    return float(solver.Objective().Value())


def resolver_heuristica_constructiva(
    df: pd.DataFrame,
    w: np.ndarray,
    g: nx.DiGraph,
    presupuesto_op: float = 120.0,
    presupuesto_infra: float = 42.0,
    piso_periferico_frac: float = 0.55,
    lote_min: float = 1.5,
) -> dict[str, Any]:
    """Heurística constructiva voraz por cobertura + LP continuo con reparación de lotes mínimos."""
    n = len(df)
    no_cubiertas = set(range(n))
    z_heur = np.zeros(n, dtype=int)
    gasto_infra = 0.0

    # Paso 1: selección voraz de centros por razón (nodos cubiertos * peso) / costo fijo
    while no_cubiertas:
        mejor_j = -1
        mejor_razon = -1.0
        for j in range(n):
            if z_heur[j] == 1:
                continue
            cf = float(df.loc[j, "costo_fijo_centro_mdp"])
            if gasto_infra + cf > presupuesto_infra + 1e-9:
                continue
            cubiertos = [i for i in no_cubiertas if (i, j) in g.edges()]
            if not cubiertos:
                continue
            razon = (len(cubiertos) + float(df.loc[j, "peso_base_territorial"])) / cf
            if razon > mejor_razon:
                mejor_razon = razon
                mejor_j = j
        if mejor_j == -1:
            break
        z_heur[mejor_j] = 1
        gasto_infra += float(df.loc[mejor_j, "costo_fijo_centro_mdp"])
        for i in list(no_cubiertas):
            if (i, mejor_j) in g.edges():
                no_cubiertas.remove(i)

    # Paso 2: resolver LP continuo con centros fijos y reparar lotes menores a lote_min
    arcos_activos = [(i, j) for (i, j) in g.edges() if z_heur[j] == 1]
    mod = pyo.ConcreteModel()
    mod.I = pyo.RangeSet(0, n - 1)
    mod.K = pyo.RangeSet(0, len(PROGRAMAS) - 1)
    mod.A = pyo.Set(initialize=arcos_activos, dimen=2)
    mod.x = pyo.Var(mod.I, mod.K, domain=pyo.NonNegativeReals)
    mod.f = pyo.Var(mod.A, domain=pyo.NonNegativeReals)

    mod.obj = pyo.Objective(
        expr=sum(float(w[i, k]) * mod.x[i, k] for i in mod.I for k in mod.K)
        - 0.015 * sum(float(g[i][j]["distancia_km"]) * mod.f[i, j] for (i, j) in mod.A),
        sense=pyo.maximize,
    )
    mod.c_pres = pyo.Constraint(
        expr=sum(mod.x[i, k] for i in mod.I for k in mod.K)
        + sum(float(g[i][j]["costo_op"]) * mod.f[i, j] for (i, j) in mod.A)
        <= presupuesto_op
    )
    mod.c_bal = pyo.Constraint(mod.I, rule=lambda m, i: sum(m.f[i, j] for j in m.I if (i, j) in arcos_activos) == sum(m.x[i, k] for k in m.K))
    mod.c_cap = pyo.Constraint(
        [j for j in range(n) if z_heur[j] == 1],
        rule=lambda m, j: sum(m.f[i, j] for i in m.I if (i, j) in arcos_activos) <= float(df.loc[j, "capacidad_centro_mdp"]),
    )
    mod.c_abs = pyo.Constraint(mod.I, rule=lambda m, i: sum(m.x[i, k] for k in mod.K) <= float(df.loc[i, "capacidad_absorcion_mdp"]))
    mod.c_piso = pyo.Constraint(mod.I, rule=lambda m, i: sum(m.x[i, k] for k in mod.K) >= float(df.loc[i, "demanda_minima_mdp"]))
    total_expr = sum(mod.x[i, k] for i in mod.I for k in mod.K)
    perif_expr = sum(mod.x[i, k] for i in mod.I if int(df.loc[i, "es_periferica"]) == 1 for k in mod.K)
    mod.c_perif = pyo.Constraint(expr=perif_expr >= piso_periferico_frac * total_expr)
    mod.c_pmin = pyo.Constraint(mod.K, rule=lambda m, k: sum(m.x[i, k] for i in mod.I) >= 0.20 * total_expr)
    mod.c_pmax = pyo.Constraint(mod.K, rule=lambda m, k: sum(m.x[i, k] for i in mod.I) <= 0.50 * total_expr)

    solver = pyo.SolverFactory("appsi_highs")
    solver.solve(mod)

    # Reparación discreta simple: fijar y_ik = 1 solo si x_ik >= lote_min (y garantizar >= 1 programa por alcaldía)
    x_cont = np.array([[float(pyo.value(mod.x[i, k])) for k in mod.K] for i in mod.I])
    y_rep = np.zeros((n, len(PROGRAMAS)), dtype=int)
    for i in range(n):
        for k in range(len(PROGRAMAS)):
            if x_cont[i, k] >= lote_min - 1e-6:
                y_rep[i, k] = 1
        if y_rep[i].sum() == 0:
            y_rep[i, int(np.argmax(w[i]))] = 1

    # Reoptimizar flujos y montos con (z_heur, y_rep) fijos para obtener solución factible del MIP
    mod2 = pyo.ConcreteModel()
    mod2.I = pyo.RangeSet(0, n - 1)
    mod2.K = pyo.RangeSet(0, len(PROGRAMAS) - 1)
    mod2.A = pyo.Set(initialize=arcos_activos, dimen=2)
    mod2.x = pyo.Var(mod2.I, mod2.K, domain=pyo.NonNegativeReals)
    mod2.f = pyo.Var(mod2.A, domain=pyo.NonNegativeReals)
    mod2.obj = pyo.Objective(
        expr=sum(float(w[i, k]) * mod2.x[i, k] for i in mod2.I for k in mod2.K)
        - 0.015 * sum(float(g[i][j]["distancia_km"]) * mod2.f[i, j] for (i, j) in mod2.A),
        sense=pyo.maximize,
    )
    mod2.c_pres = pyo.Constraint(
        expr=sum(mod2.x[i, k] for i in mod2.I for k in mod2.K)
        + sum(float(g[i][j]["costo_op"]) * mod2.f[i, j] for (i, j) in mod2.A)
        <= presupuesto_op
    )
    mod2.c_bal = pyo.Constraint(mod2.I, rule=lambda m, i: sum(m.f[i, j] for j in m.I if (i, j) in arcos_activos) == sum(m.x[i, k] for k in m.K))
    mod2.c_cap = pyo.Constraint(
        [j for j in range(n) if z_heur[j] == 1],
        rule=lambda m, j: sum(m.f[i, j] for i in m.I if (i, j) in arcos_activos) <= float(df.loc[j, "capacidad_centro_mdp"]),
    )
    mod2.c_lmin = pyo.Constraint(mod2.I, mod2.K, rule=lambda m, i, k: m.x[i, k] >= lote_min * int(y_rep[i, k]))
    mod2.c_lmax = pyo.Constraint(mod2.I, mod2.K, rule=lambda m, i, k: m.x[i, k] <= float(df.loc[i, "capacidad_absorcion_mdp"]) * int(y_rep[i, k]))
    mod2.c_piso = pyo.Constraint(mod2.I, rule=lambda m, i: sum(m.x[i, k] for k in m.K) >= float(df.loc[i, "demanda_minima_mdp"]))
    tot2 = sum(mod2.x[i, k] for i in mod2.I for k in mod2.K)
    per2 = sum(mod2.x[i, k] for i in mod2.I if int(df.loc[i, "es_periferica"]) == 1 for k in mod2.K)
    mod2.c_perif = pyo.Constraint(expr=per2 >= piso_periferico_frac * tot2)
    mod2.c_pmin = pyo.Constraint(mod2.K, rule=lambda m, k: sum(m.x[i, k] for i in mod2.I) >= 0.20 * tot2)
    mod2.c_pmax = pyo.Constraint(mod2.K, rule=lambda m, k: sum(m.x[i, k] for i in mod2.I) <= 0.50 * tot2)
    solver.solve(mod2)

    return {
        "objetivo": float(pyo.value(mod2.obj)),
        "centros_abiertos": int(z_heur.sum()),
        "costo_fijo_total_mdp": float(gasto_infra),
    }


def generar_figuras(
    df: pd.DataFrame,
    dist: np.ndarray,
    lp_res: dict[str, Any],
    rel_res: dict[str, Any],
    mip_res: dict[str, Any],
    heur_res: dict[str, Any],
    escenarios: list[dict[str, Any]],
    rutas: dict[str, Path],
) -> None:
    """Exporta automáticamente cuatro figuras en PDF y PNG sin edición manual."""
    apply_publication_style(font_size=9.5)

    # Figura 1: Remesas 4Q vs Rezago de inclusión por alcaldía
    df_ord = df.sort_values("remesas_4q_musd", ascending=True)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    colores = ["#0F766E" if p == 1 else "#1D4ED8" for p in df_ord["es_periferica"]]
    ax.barh(df_ord["alcaldia"], df_ord["remesas_4q_musd"], color=colores, alpha=0.9)
    ax.set_xlabel("Remesas acumuladas de cuatro trimestres (millones de dólares)")
    ax.set_title("Remesas recientes por alcaldía (2025-Q3 a 2026-Q2) · Verde: periférica, Azul: central")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(rutas["figuras"] / f"fig1_remesas_alcaldias.{ext}", dpi=300)
    plt.close(fig)

    # Figura 2: Comparación de modelos (LP Base, Relajación MIP, MIP Exacto y Heurística)
    nombres_m = ["LP Base\n(Fase 2)", "Relajación LP\n(Fase 3)", "MIP Exacto\n(HiGHS)", "Heurística\n(Voraz+Redondeo)"]
    valores_m = [lp_res["objetivo"], rel_res["objetivo"], mip_res["objetivo"], heur_res["objetivo"]]
    col_m = ["#334155", "#0284C7", "#0F766E", "#D97706"]
    fig, ax = plt.subplots(figsize=(7.6, 4.0))
    barras = ax.bar(nombres_m, valores_m, color=col_m, width=0.55)
    ax.set_ylabel("Valor objetivo de impacto ponderado")
    ax.set_title("Comparación estructural: modelo lineal, relajación, MIP exacto y heurística")
    ax.set_ylim(0, max(valores_m) * 1.16)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for b, val in zip(barras, valores_m):
        ax.text(b.get_x() + b.get_width() / 2, val + 1.2, f"{val:.2f}", ha="center", va="bottom", fontweight="bold")
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(rutas["figuras"] / f"fig2_lp_vs_mip_brecha.{ext}", dpi=300)
    plt.close(fig)

    # Figura 3: Red geográfica de centros abiertos y flujos de atención en CDMX
    fig, ax = plt.subplots(figsize=(7.4, 5.4))
    z_opt = mip_res["z"]
    for (i, j), flujo in mip_res["flujos"].items():
        if i != j:
            ax.plot(
                [df.loc[i, "longitud"], df.loc[j, "longitud"]],
                [df.loc[i, "latitud"], df.loc[j, "latitud"]],
                color="#64748B",
                linewidth=0.7 + 0.14 * flujo,
                alpha=0.7,
                zorder=1,
            )
    for i in range(len(df)):
        es_centro = z_opt[i] > 0.5
        ax.scatter(
            df.loc[i, "longitud"],
            df.loc[i, "latitud"],
            s=170 if es_centro else 65,
            color="#0F766E" if es_centro else "#94A3B8",
            edgecolors="#0F172A",
            linewidth=1.1 if es_centro else 0.6,
            zorder=3,
        )
        ax.annotate(
            str(df.loc[i, "alcaldia"]).replace(" de Morelos", "").replace("La Magdalena ", "Mag. "),
            (float(df.loc[i, "longitud"]), float(df.loc[i, "latitud"])),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=7.5,
            fontweight="bold" if es_centro else "normal",
        )
    ax.set_xlabel("Longitud")
    ax.set_ylabel("Latitud")
    ax.set_title("Red óptima de centros de inclusión financiera y coinversión (verde = centro abierto)")
    ax.grid(True, linestyle=":", alpha=0.35)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(rutas["figuras"] / f"fig3_red_centros_cdmx.{ext}", dpi=300)
    plt.close(fig)

    # Figura 4: Análisis de escenarios de política pública
    fig, ax1 = plt.subplots(figsize=(8.0, 4.2))
    esc_nom = [e["nombre"] for e in escenarios]
    esc_obj = [e["objetivo"] for e in escenarios]
    esc_perif = [e["participacion_periferica_pct"] for e in escenarios]
    x_pos = np.arange(len(esc_nom))
    ax1.bar(x_pos - 0.18, esc_obj, width=0.35, color="#1D4ED8", label="Impacto ponderado (eje izq.)")
    ax1.set_ylabel("Impacto ponderado (Z)", color="#1D4ED8")
    ax1.set_ylim(0, max(esc_obj) * 1.22)
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(esc_nom)
    ax2 = ax1.twinx()
    ax2.bar(x_pos + 0.18, esc_perif, width=0.35, color="#0F766E", label="Asignación periférica % (eje der.)")
    ax2.set_ylabel("Participación periférica (%)", color="#0F766E")
    ax2.set_ylim(0, 100)
    ax1.set_title("Desempeño y equidad territorial en cuatro escenarios de política pública")
    ax1.grid(axis="y", linestyle="--", alpha=0.3)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(rutas["figuras"] / f"fig4_escenarios_sensibilidad.{ext}", dpi=300)
    plt.close(fig)


def exportar_tablas_latex(
    df: pd.DataFrame,
    lp_res: dict[str, Any],
    rel_res: dict[str, Any],
    mip_res: dict[str, Any],
    heur_res: dict[str, Any],
    escenarios: list[dict[str, Any]],
    rutas: dict[str, Path],
) -> None:
    """Exporta automáticamente cuatro tablas LaTeX con formato booktabs."""
    # Tabla 1: Top 8 y resumen de las 16 alcaldías (ordenado por remesas)
    t1_df = df.sort_values("remesas_4q_musd", ascending=False).copy()
    lineas_t1 = [
        "\\begin{tabular}{llrrrr}",
        "\\toprule",
        "\\textbf{Alcald\\'ia} & \\textbf{Tipo} & \\textbf{Remesas 4Q (MUSD)} & \\textbf{Var. anual (\\%)} & \\textbf{Rezago} & \\textbf{Tope abs. (MDP)} \\\\",
        "\\midrule",
    ]
    for _, r in t1_df.iterrows():
        tipo = "Perif\\'erica" if int(r["es_periferica"]) == 1 else "Central"
        lineas_t1.append(
            f"{r['alcaldia']} & {tipo} & {r['remesas_4q_musd']:.2f} & {r['crecimiento_anual_pct']:+.1f} & {r['indice_rezago_inclusion']:.2f} & {r['capacidad_absorcion_mdp']:.2f} \\\\"
        )
    lineas_t1.extend(["\\bottomrule", "\\end{tabular}"])
    (rutas["tablas"] / "tab1_descriptivos_remesas.tex").write_text("\n".join(lineas_t1), encoding="utf-8")

    # Tabla 2: Comparación de modelos
    brecha_int = 100.0 * (rel_res["objetivo"] - mip_res["objetivo"]) / rel_res["objetivo"]
    brecha_heur = 100.0 * (mip_res["objetivo"] - heur_res["objetivo"]) / mip_res["objetivo"]
    lineas_t2 = [
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "\\textbf{Formulación / M\\'etodo} & \\textbf{Objetivo ($Z$)} & \\textbf{Coinv. (MDP)} & \\textbf{Centros} & \\textbf{Brecha (\\%)} \\\\",
        "\\midrule",
        f"Modelo lineal base (Fase 2, \\texttt{{HiGHS}}) & {lp_res['objetivo']:.4f} & {lp_res['x'].sum():.2f} & --- & --- \\\\",
        f"Relajaci\\'on lineal del MIP (Fase 3) & {rel_res['objetivo']:.4f} & {rel_res['coinversion_total_mdp']:.2f} & {rel_res['centros_abiertos']} & --- \\\\",
        f"MIP exacto en red (\\texttt{{HiGHS}} / \\texttt{{SCIP}}) & {mip_res['objetivo']:.4f} & {mip_res['coinversion_total_mdp']:.2f} & {mip_res['centros_abiertos']} & {brecha_int:.2f}\\textsuperscript{{a}} \\\\",
        f"Heur\\'istica constructiva + redondeo & {heur_res['objetivo']:.4f} & --- & {heur_res['centros_abiertos']} & {brecha_heur:.2f}\\textsuperscript{{b}} \\\\",
        "\\bottomrule",
        "\\end{tabular}",
    ]
    (rutas["tablas"] / "tab2_comparacion_modelos.tex").write_text("\n".join(lineas_t2), encoding="utf-8")

    # Tabla 3: Precios sombra más informativos del LP base
    ps_ord = sorted(lp_res["precios_sombra"], key=lambda d: abs(d["precio_sombra"]), reverse=True)[:8]
    lineas_t3 = [
        "\\begin{tabular}{lrr}",
        "\\toprule",
        "\\textbf{Restricci\\'on activa o estructural} & \\textbf{Precio sombra} & \\textbf{Holgura} \\\\",
        "\\midrule",
    ]
    for item in ps_ord:
        nombre = item["restriccion"].replace("_", " ")
        lineas_t3.append(f"{nombre} & {item['precio_sombra']:.4f} & {item['holgura']:.4f} \\\\")
    lineas_t3.extend(["\\bottomrule", "\\end{tabular}"])
    (rutas["tablas"] / "tab3_precios_sombra.tex").write_text("\n".join(lineas_t3), encoding="utf-8")

    # Tabla 4: Escenarios de política pública
    lineas_t4 = [
        "\\begin{tabular}{lrrrrr}",
        "\\toprule",
        "\\textbf{Escenario} & \\textbf{Objetivo ($Z$)} & \\textbf{Coinv. (MDP)} & \\textbf{Centros} & \\textbf{Infra. (MDP)} & \\textbf{Perif. (\\%)} \\\\",
        "\\midrule",
    ]
    for esc in escenarios:
        nom_tex = esc["nombre"].replace(chr(10), " ").replace("%", "\\%")
        lineas_t4.append(
            f"{nom_tex} & {esc['objetivo']:.4f} & {esc['coinversion_mdp']:.2f} & {esc['centros_abiertos']} & {esc['costo_fijo_mdp']:.2f} & {esc['participacion_periferica_pct']:.1f} \\\\"
        )
    lineas_t4.extend(["\\bottomrule", "\\end{tabular}"])
    (rutas["tablas"] / "tab4_escenarios_politica.tex").write_text("\n".join(lineas_t4), encoding="utf-8")


def main() -> None:
    """Ejecuta toda la tubería matemática, verifica equivalencia entre solucionadores y exporta resultados."""
    rutas = obtener_rutas()
    df, _, meta = preparar_datos(rutas)
    dist = calcular_matriz_distancias(df)
    w = construir_pesos_lp(df)

    # 1. Fase 2: LP base en tres solucionadores
    lp_scipy = resolver_lp_scipy(df, w, presupuesto=120.0, piso_periferico_frac=0.55)
    lp_pyomo_val = resolver_lp_pyomo(df, w, presupuesto=120.0, piso_periferico_frac=0.55)
    lp_ortools_val = resolver_lp_ortools(df, w, presupuesto=120.0, piso_periferico_frac=0.55)

    verify_solver_agreement(
        {"SciPy LP": lp_scipy["objetivo"], "Pyomo LP": lp_pyomo_val, "OR-Tools LP": lp_ortools_val},
        tol=1e-4,
    )

    # 2. Fase 3: MIP exacto, relajación lineal, OR-Tools SCIP y heurística
    g_base = construir_grafo_cobertura(df, dist, d_max_km=10.0)
    mip_rel = resolver_mip_pyomo(df, w, g_base, es_relajacion=True)
    mip_exacto = resolver_mip_pyomo(df, w, g_base, es_relajacion=False)
    mip_ortools_val = resolver_mip_ortools(df, w, g_base)
    verify_solver_agreement({"Pyomo MIP": mip_exacto["objetivo"], "OR-Tools MIP": mip_ortools_val}, tol=1e-4)

    heur_res = resolver_heuristica_constructiva(df, w, g_base)
    brecha_integralidad_pct = 100.0 * (mip_rel["objetivo"] - mip_exacto["objetivo"]) / mip_rel["objetivo"]
    brecha_heuristica_pct = 100.0 * (mip_exacto["objetivo"] - heur_res["objetivo"]) / mip_exacto["objetivo"]

    # 3. Cuatro escenarios de política pública
    perif_mask = df["es_periferica"].to_numpy() == 1
    caps_choque = df["capacidad_absorcion_mdp"].to_numpy().copy()
    caps_choque[perif_mask] = np.maximum(df["demanda_minima_mdp"].to_numpy()[perif_mask], 0.85 * caps_choque[perif_mask])

    configs_esc = [
        ("Escenario Base", 120.0, 42.0, 0.55, 10.0, None),
        ("Recorte Fiscal\n(-20 %)", 96.0, 36.0, 0.55, 10.0, None),
        ("Choque Remesas\n(-15 % Perif.)", 120.0, 42.0, 0.55, 10.0, caps_choque),
        ("Equidad Estricta\n(65 % Perif.)", 120.0, 46.0, 0.65, 8.5, None),
    ]
    escenarios: list[dict[str, Any]] = []
    for nom, p_op, p_inf, p_per, d_km, caps_ov in configs_esc:
        g_esc = construir_grafo_cobertura(df, dist, d_max_km=d_km)
        sol = resolver_mip_pyomo(
            df, w, g_esc, presupuesto_op=p_op, presupuesto_infra=p_inf, piso_periferico_frac=p_per, abs_caps_override=caps_ov
        )
        perif_asig = float(sol["x"][perif_mask].sum())
        escenarios.append(
            {
                "nombre": nom,
                "objetivo": round(sol["objetivo"], 4),
                "coinversion_mdp": round(sol["coinversion_total_mdp"], 4),
                "centros_abiertos": sol["centros_abiertos"],
                "costo_fijo_mdp": round(sol["costo_fijo_total_mdp"], 4),
                "participacion_periferica_pct": round(100.0 * perif_asig / sol["coinversion_total_mdp"], 4),
            }
        )

    generar_figuras(df, dist, lp_scipy, mip_rel, mip_exacto, heur_res, escenarios, rutas)
    exportar_tablas_latex(df, lp_scipy, mip_rel, mip_exacto, heur_res, escenarios, rutas)

    # Fijar requirements.txt desde el entorno verificado
    pkgs = ["numpy", "pandas", "scipy", "pyomo", "highspy", "ortools", "networkx", "matplotlib", "requests"]
    req_lines = [f"{p}=={importlib_metadata.version(p)}" for p in pkgs]
    (rutas["raiz"] / "requirements.txt").write_text("\n".join(req_lines) + "\n", encoding="utf-8")

    centros_nombres = [str(df.loc[j, "alcaldia"]) for j in range(len(df)) if mip_exacto["z"][j] > 0.5]
    top_3_rem = df.sort_values("remesas_4q_musd", ascending=False).head(3)[["alcaldia", "remesas_4q_musd"]].to_dict("records")

    resumen = {
        "meta_datos": meta,
        "top_3_alcaldias_remesas": top_3_rem,
        "fase_2_lp": {
            "objetivo_scipy": round(lp_scipy["objetivo"], 4),
            "objetivo_pyomo": round(lp_pyomo_val, 4),
            "objetivo_ortools": round(lp_ortools_val, 4),
            "coinversion_total_mdp": round(float(lp_scipy["x"].sum()), 4),
            "participacion_periferica_pct": round(100.0 * float(lp_scipy["x"][perif_mask].sum()) / float(lp_scipy["x"].sum()), 4),
            "precios_sombra_principales": lp_scipy["precios_sombra"][:6],
        },
        "fase_3_mip": {
            "objetivo_relajacion": round(mip_rel["objetivo"], 4),
            "objetivo_mip_pyomo": round(mip_exacto["objetivo"], 4),
            "objetivo_mip_ortools": round(mip_ortools_val, 4),
            "objetivo_heuristica": round(heur_res["objetivo"], 4),
            "brecha_integralidad_pct": round(brecha_integralidad_pct, 4),
            "brecha_heuristica_pct": round(brecha_heuristica_pct, 4),
            "centros_abiertos_nombres": centros_nombres,
            "costo_fijo_total_mdp": round(mip_exacto["costo_fijo_total_mdp"], 4),
            "coinversion_total_mdp": round(mip_exacto["coinversion_total_mdp"], 4),
        },
        "escenarios": escenarios,
    }
    (rutas["datos"] / "resultados_resumen.json").write_text(
        json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(resumen, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
