# Reglas de este repositorio (Demo de SAVA Stock)

Demo pública con un negocio FICTICIO («Demo SAVA Stock»). Nunca nombres, marcas, precios ni datos de
clientes reales. La marca vino/oro es de ejemplo.


1. Dinero siempre `int` COP (`core.money`). Nada de `float`.
2. Cortes de día/semana/mes en `America/Bogota` (`core.timeutil`); nunca `datetime.now()` en `core/`.
3. Toda escritura dentro de `Store.transaction()`; si algo falla no queda nada a medias.
4. Stock = Σ `movimientos`; nunca negativo; cada cambio deja una fila de movimiento.
5. Texto libre por `core.textos.limpiar()` antes de guardar.
6. `core/` sin Streamlit, con pruebas (cobertura ≥ 85 %); `views/` solo interfaz; `ruff check .` limpio.
7. Estilo con `.streamlit/config.toml` (identidad oficial de SAVA) y el CSS de `views/ui.py` con las variables `--sb-*`
   que arma `core/paleta.py` (el vino y oro de la demo es una paleta más). Ningún color fijo en las pantallas; nunca
   `.st-emotion-cache-*`.
8. Secretos solo en `st.secrets`; nunca datos reales ni tokens en el repositorio.
9. SAVA no emite factura electrónica DIAN.
10. Rapidez: cálculos de pantalla con `store.memo()` (por versión de la base), pantallas interactivas en `st.fragment`,
    archivos pesados (PDF, Excel) con `download_button(data=callable)`.
11. Varios negocios, un solo repositorio de código: `?n=<enlace>` elige el negocio (`core/tenants.py`). Cada uno escribe
    **solo** bajo `negocios/<enlace>/` del repositorio de datos. Máximo 3 negocios por repositorio de datos.
12. Un negocio de `?n=` se guarda partido por mes (`core/particionado.py`); nunca leer ni escribir esos archivos sin pasar
    por `BackendParticionado`.
13. Nunca crear un repositorio por cliente. Un cliente nuevo = una fila en el registro (pantalla «Negocios»).
14. **Sin tablas tipo Excel** en pantalla (`st.dataframe`, `st.data_editor`, `st.table`): tarjetas y listas de
    `views/tarjetas.py`. Una prueba lo exige. Excel solo para descargar o cargar archivos.
15. **La clave nunca se muestra en la portada**, tampoco en la demo. Ni la clave ni la regla para armarla van en el código,
    las pruebas o la documentación (el repo es público).
16. Una base que no se pudo leer nunca se trata como vacía: se levanta `BaseNoDisponibleError` y no se guarda encima.
17. `core/storage.py`, `core/particionado.py`, `core/auth.py`, `core/paleta.py`, `core/logo.py` y `views/tarjetas.py` son los
    mismos de SAVA Basic: un arreglo en uno se lleva al otro.

## Cuando Joseph diga… (pasos exactos en `docs/ARQUITECTURA_MULTINEGOCIO.md`)

| Instrucción | Qué hacer |
|---|---|
| «Crea el negocio X» | Pantalla «Negocios» (`?admin=1`); no editar código. Entregar enlace y clave una sola vez. |
| «Ponle el color y el logo a X» | «Negocios» → el negocio → «Guardar color y logo». |
| «Pausa / reactiva a X» | «Negocios» → el negocio → «Pausar el programa». Los datos se conservan. |
| «Ya son más de 3 negocios» | Receta 6: segundo repositorio de datos + segundo token, mismo código. |
| «Entrega al cliente (mes 6)» | Receta 8. |
