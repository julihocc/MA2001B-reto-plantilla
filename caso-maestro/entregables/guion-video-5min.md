# Guion de video técnico de cinco minutos — Caso maestro continuo (`MA2001B`)

**Duración total:** 5 minutos exactos (`0:00` a `5:00`)  
**Participantes:** cuatro integrantes del equipo (todos participan en cámara o voz explicando una sección verificable de su autoría).

---

## 0:00 a 1:05 — Problema económico y datos de Data México (Integrante 1: Responsable de Datos y Reproducibilidad)

- **En pantalla:** diapositiva inicial del póster y Figura 1 (`fig1_remesas_alcaldias.png`).
- **Guion:**
  > «En la Ciudad de México, los flujos de remesas alcanzaron **4,403.08 millones de dólares** entre el tercer trimestre de 2025 y el segundo trimestre de 2026 según el cuadro municipal del Banco de México en Data México. Sin embargo, al analizar la serie histórica de 918 registros de 2013 a 2026, detectamos una paradoja territorial: las tres alcaldías con mayor cobro registrado —Cuauhtémoc con 518.70 millones, Benito Juárez con 510.50 millones y Miguel Hidalgo con 474.46 millones— concentran infraestructura bancaria central, mientras alcaldías periféricas como Milpa Alta, Tláhuac e Iztapalapa presentan los mayores rezagos de inclusión financiera. Nuestro repositorio consulta directamente la interfaz de Data México con respaldo en instantánea fechada cargada por ruta relativa portable y audita el 0.80 % de registros no informados.»

## 1:05 a 2:20 — Formulación matemática y verificación lineal (Integrante 2: Responsable de Formulación y Optimización)

- **En pantalla:** bloque de ecuaciones del artículo en LaTeX y salida de verificación cruzada en Google Colab.
- **Guion:**
  > «Para convertir esta brecha en decisiones presupuestales replicables, formulamos primero un modelo lineal base que asigna 120 millones de pesos entre dieciséis alcaldías y tres programas: microcréditos, capacitación técnica y digitalización. El modelo incorpora cuatro familias de restricciones estructurales: techo presupuestal, capacidad de absorción ligada a remesas, pisos mínimos de equidad con al menos 55 % en alcaldías periféricas y balance programático. Verificamos la formulación de manera independiente en `SciPy`, `Pyomo` con `HiGHS` y `Google OR-Tools`, coincidiendo en un valor objetivo óptimo de **97.4818**, con **77.58 %** dirigido a la periferia. Además, los precios sombra muestran que cada millón adicional en Iztapalapa o Tlalpan aumenta el impacto social, mientras los pisos obligatorios en alcaldías centrales generan costo de oportunidad negativo.»

## 2:20 a 3:40 — Extensión discreta, red en `NetworkX` y heurística (Integrante 3: Co-responsable de Optimización / Facilitador)

- **En pantalla:** Figura 2 (`fig2_lp_vs_mip_brecha.png`) y Figura 3 (`fig3_red_centros_cdmx.png`).
- **Guion:**
  > «En la Fase 3 pasamos del modelo continuo a una red capacitada de centros presenciales de inclusión financiera con un presupuesto de infraestructura de 42 millones de pesos y un radio máximo de traslado de diez kilómetros en `NetworkX`, añadiendo lotes mínimos de 1.5 millones por programa. Al resolver el problema entero mixto con `HiGHS` y `SCIP` en `Google OR-Tools`, el modelo selecciona **seis centros estratégicos** —Gustavo A. Madero, Iztapalapa, La Magdalena Contreras, Milpa Alta, Álvaro Obregón y Xochimilco— con un costo fijo de 41.90 millones, 104.66 millones en coinversión neta y un objetivo óptimo de **79.4790**. Frente a su relajación lineal de 85.3020, la brecha de integralidad es de **6.83 %**. Asimismo, nuestra heurística constructiva voraz con redondeo logra **78.3492**, quedando a solo **1.42 %** del óptimo exacto.»

## 3:40 a 5:00 — Escenarios para la Secretaría de Desarrollo Económico y cierre (Integrante 4: Responsable de Evidencia y Editorial)

- **En pantalla:** Figura 4 (`fig4_escenarios_sensibilidad.png`) y Tabla 4 de escenarios.
- **Guion:**
  > «Evaluamos cuatro escenarios de política pública. Ante un recorte fiscal del 20 %, el impacto cae a 57.2004 y la participación periférica baja a 67.25 % porque las cuotas centrales fijas absorben mayor proporción del presupuesto. En cambio, ante un choque externo del 15 % menos en remesas periféricas, la red mantiene **78.9457** de impacto, mostrando alta resiliencia. Finalmente, exigir un radio máximo de 8.5 kilómetros y 65 % de piso periférico solo cuesta 1.03 % de impacto y 0.80 millones adicionales en infraestructura. Todo el código en Google Colab, el guion de auditoría automática y el manuscrito en LaTeX están listos para que la Secretaría de Desarrollo Económico de la Ciudad de México los reejecute sin licencias comerciales. Muchas gracias.»
