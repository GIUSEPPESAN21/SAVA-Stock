# Arquitectura multinegocio de SAVA Stock (suscripción)

Manual para Joseph y para cualquier agente que trabaje en este repo. Cuando llegue una instrucción de la lista de
recetas (sección 4), se hace tal cual está escrito aquí. Si la instrucción no cabe en ninguna receta, se cuenta y se
pregunta antes de inventar.

## 1. La idea

| Pieza | Regla |
|---|---|
| Código | **Un solo repositorio** (`SAVA-Stock`, público). Nunca uno por cliente. |
| Datos | Un repositorio **privado** de datos con **como máximo 3 negocios**. Si hay más, se abre otro repositorio de datos, no otro de código. |
| Un negocio | Una carpeta: `negocios/<enlace>/catalogo.xlsx` + `negocios/<enlace>/operacion/AAAA-MM.xlsx` (un archivo por mes). |
| Entrada | `https://<app>.streamlit.app/?n=<enlace>`. Sin `?n=` es el negocio principal (`SAVA_STOCK_DB.xlsx`). |
| Personalización | Es **dato, no código**: nombre, tipo (tienda general o estanco), color, logo y clave. Todo en `negocios/_registro.json`; el logo en `negocios/<enlace>/logo.png`. |
| Token | **Un token por repositorio de datos**, no uno por cliente. Cada negocio solo escribe en su carpeta. |
| Clave | Cada negocio tiene la suya (PBKDF2). La demo (sin `?n=`) usa `APP_PASSWORD` y no la muestra en pantalla. Nada de claves en el código. |

Un cliente de la suscripción cabe aquí si le sirven estas pantallas. Si necesita usuarios por rol es SAVA Stock · licencia
(otro programa), y si pide pantallas propias se habla antes con Joseph.

## 2. Por qué está hecho así (cifras medidas)

> Las cifras de esta sección y de la 3 se midieron en **SAVA Basic**, que guarda con el mismo código (`core/storage.py` y
> `core/particionado.py`). En Stock no se han repetido: sirven como referencia, no como medición propia.

El `Store` tiene todo el libro en memoria y cada guardado reescribe el archivo completo. Con un solo Excel por
negocio, el peso de **cada** guardado crece con todo el historial. Se midió con el código real
(`python scripts/medir_almacenamiento.py`, un guardado por venta, 15 ventas al día, perfil perfumería, 6 meses):

| Modelo | Escrito al repositorio en 6 meses | Peso de un guardado al final |
|---|---|---|
| Un libro por negocio | 460,5 MB | 325 KB |
| Libro partido por mes (actual) | 97,4 MB | 61 KB |

Son 4,7 veces menos a los 6 meses, y la diferencia sigue abriéndose porque el guardado de un mes ya no arrastra los
anteriores. En el primer mes casi no hay ganancia (18,3 MB contra 17,0 MB): el beneficio aparece con el tiempo.

Tienda general muy movida (30 ventas al día, 60 guardados al día, 6 meses):

| Modelo | Escrito al repositorio en 6 meses | Peso de un guardado al final |
|---|---|---|
| Un libro por negocio | 3.528,6 MB | 634 KB |
| Libro partido por mes (actual) | 680,8 MB | 113 KB |

Son 5,2 veces menos. Pero **681 MB cada 6 meses es 1,4 GB al año para un solo negocio**: el corte mensual no basta
para una tienda así. Lo que manda el crecimiento es *guardados al día × peso del guardado*; ver sección 3.

Lo que **no** sirvió: guardar solo el catálogo aparte ahorra cerca de 4 % (el catálogo pesa ~3 KB sobre ~8 KB de
base vacía del Excel). Se mantiene `catalogo.xlsx` separado porque no cuesta nada, pero la ganancia real es el corte
mensual.

Límites del lado de GitHub (documentación oficial; revisarlos antes de prometer algo al cliente):
- API autenticada: 5.000 solicitudes por hora por token.
- Límite secundario: cerca de 500 solicitudes que crean contenido por hora (y 80 por minuto). GitHub no aclara si
  se cuenta por token, por repositorio o por usuario: por eso se deja margen.
- Repositorio: recomendado por debajo de 1 GB, y 5 GB como tope fuerte.

## 3. Presupuesto de capacidad

- **Guardados por hora** por negocio ≤ 3600 / `GUARDADO_INTERVALO_S`. Con 30 s son 120. Tres negocios, 360 por hora,
  por debajo de los ~500. El primer guardado tras un rato quieto sale de inmediato; los siguientes se agrupan.
  «Salir» no espera.
- **Crecimiento del repositorio** ≈ guardados al día × peso del guardado (git guarda cada versión y un .xlsx ya
  viene comprimido, así que los bytes escritos son una buena estimación de lo que crece el repositorio). Con los dos
  casos medidos, y ya partido por mes:

  | Caso | MB por año y negocio | Un negocio llega a 1 GB en | Tres negocios llegan a 1 GB en |
  |---|---|---|---|
  | Perfumería, 15 guardados al día | ~195 | ~5 años | ~1,7 años |
  | Tienda general, 60 guardados al día | ~1.360 | ~9 meses | ~3 meses |

  Son simulaciones con el código real, no clientes reales; la proyección a un año duplica la de 6 meses (el crecimiento
  real es algo mayor porque el mes en curso pesa más con el tiempo). Si una tienda hace más de ~30 ventas al día,
  hay que actuar desde el primer día: subir `GUARDADO_INTERVALO_S` a 120 o más para agrupar más guardados (su efecto
  en la cantidad de guardados **no se ha medido**: depende de cuántas ventas caen juntas), y planear la receta 9
  (Postgres) para ese negocio. La barrera de 1 GB es una recomendación de GitHub, no un corte; el tope fuerte es 5 GB.
- El tope de guardados **no** reduce el peso de cada guardado; lo que reduce el peso es el corte por mes.
- Riesgo asumido: si la app se cae dentro de una ráfaga de cambios, se pierden los últimos segundos que aún no se
  habían subido (como máximo `GUARDADO_INTERVALO_S`). «Salir» y el cierre normal sí suben todo.

## 4. Recetas (pasos exactos)

**1. Crear un negocio.** Secrets de la app: `MASTER_PASSWORD`. Abrir la app con `?admin=1` → «Negocios» → nombre, tipo,
color y logo (opcionales), clave opcional → «Crear negocio». Copiar enlace y clave (se muestran una vez). No se toca código ni se crea ningún repo.
Verifica: abrir `?n=<enlace>` y entrar.

**2. Cambiar la clave de un negocio.** «Negocios» → «Negocios creados» → el negocio → «Cambiar la clave». Entregarla por WhatsApp una sola vez.

**3. Pausar o retirar un negocio.** «Negocios» → el negocio → «Pausar el programa»: nadie entra y los datos quedan
guardados; «Reactivar» lo devuelve igual. Para retirarlo del todo: receta 8 (copia para el cliente) y, solo si Joseph
lo decide, quitar su entrada del registro y borrar la carpeta `negocios/<enlace>/`.

**4. Personalizar para un cliente.** Color y logo: «Negocios» → el negocio → «Guardar color y logo». Con un solo
color se arma toda la paleta (`core/paleta.py`), y se oscurece lo necesario para que el texto siempre se lea; el logo se
achica y se guarda como PNG. El tipo «estanco» pide confirmar la mayoría de edad al vender; «general» no.
Si pide campos, pantallas o flujos propios: no se tocan aquí sin hablarlo con Joseph, porque el cambio les llega a todos.

**5. Medir capacidad.**
1. Tamaño del repositorio de datos: `gh api repos/<dueño>/<datos> --jq .size` (KB).
2. Proyección: `python scripts/medir_almacenamiento.py --meses 12 --ventas-dia <N> --guardados-por-venta 1`.
3. Si el repositorio pasa de 500 MB, o la proyección dice que pasa de 1 GB en menos de 12 meses → receta 7.

**6. Más de 3 negocios.** Crear un segundo repositorio **privado** de datos, un token fine-grained solo sobre ese repositorio
(Contents: read & write) y una **segunda app de Streamlit con el mismo código** cuyos secrets apunten a ese repositorio
(`GITHUB_REPO`, `GITHUB_TOKEN`). El código sigue siendo el mismo repo; no hay fork.

**7. Repositorio de datos que crece.** En orden: (a) subir `GUARDADO_INTERVALO_S` a 120 o más (agrupa más guardados; no se ha medido cuánto); (b) exportar los meses
cerrados con receta 8 y borrarlos de `operacion/` (los archivos viejos no se vuelven a escribir, pero siguen ocupando
espacio en el historial); (c) si aun así pasa de 1 GB, mover ese negocio a un repositorio de datos nuevo (receta 6) o
a Postgres gratuito (receta 9).

**8. Exportar o entregar un negocio (copia de seguridad, mes 6).**
`GITHUB_TOKEN=<token> python scripts/exportar_negocio.py --repo <dueño>/<datos> --negocio <enlace> --salida libro.xlsx`.
Solo lee. El libro trae catálogo y todos los meses. Para entregarlo al cliente: crear su repositorio privado de datos
y su app de Streamlit, subir `libro.xlsx` como `SAVA_STOCK_DB.xlsx` y apuntar `GITHUB_REPO`/`GITHUB_TOKEN` a su
repositorio (la app sin `?n=` abre ese libro). SAVA Care cubre 6 meses; después el mantenimiento es por solicitud.

**9. Cuándo pasar a Postgres (Neon gratis).** No antes de necesitarlo. Señales: más de 3 negocios en el mismo
repositorio, más de 500 MB, o tiempo de guardado molesto para el cajero. Neon gratis: 100 CU-hora al mes y 1 GB por
proyecto (verificar en neon.com/pricing antes de decidir). Implica un `Backend` nuevo (el `Store` y las pantallas no
cambian) y pruebas; es un trabajo aparte.

**10. GitHub responde 403 o 429.** Es el límite secundario (el mensaje lo distingue de un token vencido). No reintentar en bucle: esperar, subir
`GUARDADO_INTERVALO_S` y revisar si hay más de 3 negocios o un token compartido con otra app.

**11. Recuperar una versión anterior.** Cada guardado es un commit del repositorio de datos: abrir el archivo en GitHub →
«History» → la versión buena → descargar, y subirla de nuevo con el mismo nombre. Hacerlo con el negocio en pausa, para
que nadie guarde encima, y reiniciar la app (Manage app → Reboot) antes de reactivarlo.

## 5. Seguridad de los datos

| Riesgo | Qué hace el programa |
|---|---|
| Dos negocios guardan al tiempo en el mismo repositorio (GitHub rechaza uno con 409) | Reintenta hasta 6 veces con espera al azar si el archivo **de ese negocio** no cambió |
| Alguien cambió el mismo archivo por fuera | No pisa nada: avisa «conflicto» y pide volver a leer |
| Token vencido o sin permiso, o GitHub caído | Lo dice en pantalla; nunca abre una base vacía ni guarda encima |
| Un mes no se puede leer | No abre la base incompleta |
| El servidor se reinicia de forma ordenada | Sube lo pendiente antes de cerrar |
| El servidor muere de golpe | **Se pueden perder hasta `GUARDADO_INTERVALO_S` segundos** (30 por defecto) |
| Prueban claves al azar | 5 fallos = 5 minutos de espera en ese navegador; 60 por hora como tope del negocio |
| Cambian la clave o dejan la sesión abierta | Se cierran las sesiones con la clave anterior; la sesión dura 12 horas desde que se ingresa la clave (también si recargan la página) y «Salir» la cierra |
| Enlaces inventados | No gastan solicitudes a GitHub |

El enlace `?n=` **no es un secreto**: lo que protege es la clave. Cada negocio debe tener la suya (mínimo 10 caracteres
o la que genera SAVA).

## 6. Reglas que no se rompen

Ver `CLAUDE.md` (reglas 1 a 17). Las que más importan aquí: ningún negocio escribe fuera de su carpeta, el token no se
duplica por cliente, nunca se crea un repositorio de código por cliente, y `core/storage.py` solo cambia a pedido.

## 7. Mapa del código

- `core/tenants.py`: negocio, registro `negocios/_registro.json`, claves.
- `core/particionado.py`: `BackendParticionado` (catálogo + un libro por mes, escribe solo lo que cambió), `ArchivosGitHub`,
  `ArchivosMemoria`.
- `core/storage.py`: `Store` (todo en memoria, transacciones, guardado en segundo plano con `intervalo_minimo`).
- `views/contexto.py`: elige el negocio por `?n=`, arma el `Store` y lee `GUARDADO_INTERVALO_S`.
- `core/paleta.py`, `core/logo.py`: colores y logo de cada negocio. `views/tarjetas.py`: tarjetas y listas (sin tablas).
- `views/negocios.py`: pantalla de administración de SAVA.
- `scripts/medir_almacenamiento.py`, `scripts/exportar_negocio.py`: medir y exportar.
