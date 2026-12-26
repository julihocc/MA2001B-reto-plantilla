# Diccionario de datos — Caso maestro continuo (`MA2001B`)

## 1. Serie histórica de remesas (`remesas_cdmx_2026-12.csv`)

- **Fuente primaria:** Banco de México, Cuadro de ingresos por remesas por municipio/alcaldía, consultado mediante la interfaz programática de [Data México](https://www.economia.gob.mx/datamexico/) (`cube=banxico_mun_income_remittances`, `State=9`).
- **Cobertura temporal observada:** `2013-Q1` a `2026-Q2` (cincuenta y cuatro trimestres).

| Variable | Tipo | Unidad | Descripción |
|---|---|---|---|
| `clave_alcaldia` | Entero | Código INEGI | Clave geoestadística de la demarcación (`9002` a `9017` para las dieciséis alcaldías; `9999` para monto no informado, excluido del modelo territorial y reportado en auditoría) |
| `alcaldia` | Texto | — | Nombre oficial de la alcaldía de la Ciudad de México |
| `trimestre_id` | Entero | `AAAAT` | Identificador numérico del trimestre |
| `trimestre` | Texto | `AAAA-QT` | Etiqueta estándar del trimestre |
| `remesas_usd` | Flotante | Dólares estadounidenses | Monto trimestral cobrado en la alcaldía |
| `remesas_musd` | Flotante | Millones de dólares | Equivalente de `remesas_usd / 1,000,000` |

## 2. Parámetros territoriales y operativos (`parametros_alcaldias_cdmx.csv`)

- **Fuentes complementarias abiertas:** claves y población del Censo de Población y Vivienda 2020 del Instituto Nacional de Estadística y Geografía; coordenadas de cabeceras de alcaldía para cálculo de distancia geodésica entre pares $(i,j)$; y supuestos paramétricos operativos transparentes calibrados para instancias en millones de pesos mexicanos (`MDP`).

| Variable | Tipo | Unidad | Descripción |
|---|---|---|---|
| `clave_alcaldia` | Entero | Código INEGI | Llave primaria de unión con `remesas_cdmx_2026-12.csv` |
| `alcaldia` | Texto | — | Nombre oficial de la alcaldía |
| `zona` | Texto | — | Macrozona geográfica dentro de la Ciudad de México |
| `es_periferica` | Binario | `{0, 1}` | Indicador de alcaldía periférica (`1`) frente a central o intermedia (`0`) |
| `latitud`, `longitud` | Flotante | Grados decimales | Coordenadas de referencia de la cabecera territorial |
| `poblacion_2020` | Entero | Habitantes | Población censal oficial 2020 |
| `costo_fijo_centro_mdp` | Flotante | Millones de pesos | Costo fijo anual de habilitar un centro de coinversión e inclusión financiera en la alcaldía |
| `capacidad_centro_mdp` | Flotante | Millones de pesos | Capacidad máxima de atención canalizable por un centro ubicado en la alcaldía |
| `demanda_minima_mdp` | Flotante | Millones de pesos | Piso mínimo de atención territorial asignado a la alcaldía |
| `costo_unitario_operacion` | Flotante | Adimensional | Costo operativo unitario por millón de pesos canalizado |
| `indice_rezago_inclusion` | Flotante | `[0, 1]` | Índice normalizado de brecha de inclusión financiera y productiva |
