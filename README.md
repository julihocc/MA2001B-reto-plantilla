# MA2001B — Plantilla del reto y caso maestro continuo

Repositorio plantilla para GitHub Classroom de la unidad de formación **MA2001B — Optimización determinista**. Incluye una carpeta base lista para equipos (`plantilla/`) y la solución completa de referencia del caso maestro continuo (`caso-maestro/`).

[![Abrir en Google Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/julihocc/MA2001B-reto-plantilla/blob/main/caso-maestro/codigo/cuaderno_caso_maestro.ipynb)

## Estructura del repositorio

- `plantilla/`: estructura inicial limpia para que cada equipo desarrolle su problema asignado de Data México (`datos/`, `codigo/`, `figuras/`, `tablas/`, `articulo/`, `poster/`, `entregables/` y `scripts/auditar_repositorio.py`).
- `caso-maestro/`: solución completa de referencia sobre coinversión productiva e inclusión financiera ligadas a remesas en las dieciséis alcaldías de la Ciudad de México.

## Uso con `mxopt` y Google Colab

Todos los guiones utilizan **rutas relativas portables** y consumen la librería abierta [`mxopt`](https://github.com/julihocc/mxopt), compatible con los **97 cubos públicos de Data México** (`mxopt cubes`, `mxopt describe`, `mxopt fetch`).

```bash
pip install -r requirements.txt
python caso-maestro/codigo/resolver_caso_maestro.py
python caso-maestro/scripts/auditar_repositorio.py
```

## Transparencia sobre inteligencia artificial generativa

Todo equipo debe documentar en su `README.md` la división de roles de autoría y el alcance exacto del uso de inteligencia artificial generativa, garantizando verificación matemática y numérica directa en Python.
