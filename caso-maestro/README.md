# Caso maestro continuo — `MA2001B` (`2711`)

**Asignación territorial de fondos de coinversión productiva e inclusión financiera ligados a flujos de remesas en las dieciséis alcaldías de la Ciudad de México**

[![Abrir en Google Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/)

Este espacio reúne la solución completa de referencia del undécimo problema de [Data México](https://www.economia.gob.mx/datamexico/) para el curso **MA2001B — Optimización determinista**, probando de extremo a extremo el flujo de investigación y desarrollo: extracción reproducible desde la interfaz programática de Data México, respaldo en instantáneas fechadas por **ruta relativa portable**, modelación lineal (`SciPy`, `Pyomo`, `Google OR-Tools`), extensión entera mixta y de redes (`NetworkX`, `HiGHS`, `SCIP`), heurística constructiva, cuatro escenarios de política pública, auditoría automática, ficha ejecutiva, artículo científico en LaTeX, póster digital y guion de video técnico.

---

## Estructura del proyecto

- `datos/descargar_remesas_cdmx.py`: extracción en vivo desde Data México (`cube=banxico_mun_income_remittances`, `State=9`) con respaldo automático en `datos/remesas_cdmx_2026-12.csv`.
- `datos/parametros_alcaldias_cdmx.csv` y `datos/diccionario_datos.md`: parámetros territoriales y diccionario completo de variables.
- `codigo/resolver_caso_maestro.py`: implementación integral de Fase 2 (modelo lineal base en tres solucionadores), Fase 3 (extensión discreta y en redes, brecha de integralidad, heurística constructiva y cuatro escenarios), exportación de figuras y tablas en LaTeX.
- `codigo/cuaderno_caso_maestro.ipynb`: cuaderno ejecutable compatible con Google Colab mediante rutas relativas portables y comprobaciones automáticas (`assert`).
- `scripts/auditar_repositorio.py`: guion de verificación automática (rutas portables, presencia de instantáneas, citas en BibTeX, ejecución del cuaderno y transparencia de inteligencia artificial).
- `entregables/ficha-ejecutiva-sedeco.pdf`: ficha ejecutiva intermedia de una página (Checkpoint 5).
- `articulo/articulo_caso_maestro.pdf`: artículo científico completo en plantilla institucional a una columna en LaTeX.
- `poster/poster_caso_maestro.pdf`: póster científico digital para la feria de cierre.
- `entregables/guion-video-5min.md`: guion cronometrado de cinco minutos con participación de los cuatro integrantes.

---

## Ejecución reproducible

```bash
pip install -r requirements.txt
python datos/descargar_remesas_cdmx.py
python codigo/resolver_caso_maestro.py
python scripts/auditar_repositorio.py
```

Todos los archivos de código leen y escriben exclusivamente mediante **rutas relativas portables** a partir de la raíz del proyecto, sin credenciales privadas ni rutas locales absolutas.

---

## Declaración de roles de autoría y transparencia sobre inteligencia artificial generativa

- **Roles de equipo (estructura de referencia):**
  - *Responsable de Datos y Reproducibilidad:* extracción en Data México, instantáneas fechadas, rutas relativas portables y auditoría limpia en Google Colab.
  - *Responsable de Formulación y Optimización:* equivalencia entre ecuaciones en LaTeX y código en `SciPy`, `Pyomo`, `Google OR-Tools` y `NetworkX`, comprobaciones dimensionales y análisis dual.
  - *Responsable de Evidencia y Editorial:* gestión de referencias en BibTeX, automatización de figuras y tablas, integración del manuscrito vivo y póster digital.
  - *Facilitador de Flujo (rotativo):* control de límites de trabajo en progreso en el tablero Kanban (`Por transferir → En progreso → Por revisar → Listo en Checkpoint`) y reporte del semáforo de triaje.
- **Transparencia sobre inteligencia artificial generativa:** se emplearon herramientas de asistencia computacional únicamente para acelerar la escritura de plantillas en Python y LaTeX y la depuración de código. Toda formulación matemática, selección de restricciones, verificación cruzada entre solucionadores (`SciPy`, `Pyomo`, `Google OR-Tools`), interpretación económica de precios sombra y validación numérica de escenarios fue verificada de forma directa mediante pruebas automáticas (`assert`) y revisión humana.
