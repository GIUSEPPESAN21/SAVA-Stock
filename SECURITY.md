# Protocolo de seguridad de SAVA Software

Vigente desde el 18 de diciembre de 2026. Aplica a **todo** cambio en este repositorio y a toda app nueva de SAVA.
Un cambio que no pase esta lista no se une a `main`.

## Reportar un problema de seguridad

Si encuentras una falla, no abras un issue público. Escríbenos por WhatsApp a SAVA Software
(https://wa.me/573222074527) con el detalle. Respondemos en el horario de soporte.

## Lista obligatoria antes de unir a `main`

### 1. Secretos
- [ ] Ningún token, clave, PIN, contraseña ni llave aparece en el código, en las pruebas, en los commits ni en los mensajes de error. Solo viven en `st.secrets` (Streamlit Cloud) y en `.streamlit/secrets.toml` local, que está en `.gitignore`.
- [ ] Los ejemplos usan valores falsos evidentes (`"..."`, `"cambia-esto"`).
- [ ] Los tokens de GitHub son *fine-grained*, limitados al único repositorio de datos de la app, con permiso solo de *Contents* (lectura y escritura) y con fecha de vencimiento.
- [ ] Si un secreto se expone, aunque sea un minuto: se revoca y se crea uno nuevo **ese mismo día**; borrar el commit no basta.

### 2. Acceso y sesiones
- [ ] Cada página revisa el rol en la lógica (`core/`), no solo ocultando botones o menús.
- [ ] Claves guardadas solo como hash lento (PBKDF2, bcrypt). Nunca texto plano en la base.
- [ ] Comparaciones de claves y PIN en tiempo constante (`hmac.compare_digest`).
- [ ] Límite de intentos fallidos guardado en el servidor, no solo en la sesión del navegador.
- [ ] La sesión vence sola y el botón Salir la borra.

### 3. Entradas y salidas
- [ ] Todo texto libre pasa por la función de limpieza del repo antes de guardarse (evita fórmulas `=`, `+`, `-`, `@` en Excel y CSV).
- [ ] Todo valor dinámico dentro de HTML (`unsafe_allow_html`, `st.html`, páginas estáticas) pasa por `html.escape`.
- [ ] Archivos subidos: solo el tipo esperado (`type=["xlsx"]`), tamaño razonable, error amable si no se pueden leer.
- [ ] Toda llamada de red lleva `timeout`.
- [ ] Los errores que ve el usuario no muestran rutas, tokens ni trazas (`showErrorDetails = "none"`).

### 4. Datos personales (Ley 1581 de 2012)
- [ ] Solo se piden los datos necesarios para la tarea, con autorización registrada.
- [ ] Teléfonos, correos y nombres de clientes solo los ven los roles que los necesitan.
- [ ] Existe forma de borrar a una persona cuando lo pida.
- [ ] Ningún dato real de clientes en el repositorio público (ni en pruebas ni en capturas): los datos viven en el repositorio privado de datos.

### 5. Páginas de pago (Bre-B y similares)
- [ ] Llave, titular y monto solo se cambian por un commit revisado; la página no acepta parámetros que los modifiquen.
- [ ] Política de seguridad de contenido (CSP), sin scripts de terceros, sin redirecciones abiertas, `rel="noopener"` en enlaces externos.

### 6. Dependencias
- [ ] Versiones acotadas en `requirements.txt`.
- [ ] `pip-audit -r requirements.txt` sin vulnerabilidades conocidas (lo corre el flujo **Seguridad** en GitHub Actions).
- [ ] Las actualizaciones de Dependabot se revisan y se unen con las pruebas en verde.

### 7. Revisión y pruebas
- [ ] Todo cambio llega por rama y *pull request*, con `ruff check .` y `pytest` en verde.
- [ ] Cambios en acceso, pagos, datos personales o secretos llevan una prueba nueva que lo cubra.
- [ ] Después de unir a `main`, se reinicia la app en Streamlit Cloud (*Reboot app*) y se verifica que abra.

## Cámara, códigos de barras y Open Food Facts (dic-2026)

- **Cámara en vivo** (`views/escaner_web/`): el permiso de la cámara lo pide el navegador y solo se usa dentro del
  navegador, cuando la persona toca «Escanear». La imagen se decodifica en el mismo equipo; al servidor **solo llega el
  texto del código**. La cámara se apaga al leer un código, al cerrar o cambiar de pestaña y a los 90 segundos sin
  lectura. No se graba ni se guarda ninguna imagen. Funciona solo en https (Streamlit Cloud lo es).
- **Foto del código** (plan B, `st.camera_input`): la foto viaja al servidor de la app solo para leer el número con
  zxing-cpp, se procesa en memoria (máximo 8 MB) y se descarta; nunca va a la base ni al repositorio.
- **Open Food Facts**: la consulta envía **solo el código de barras** (GET a `world.openfoodfacts.org`, `timeout` de
  5 s, sin redirecciones, encabezado `User-Agent` del programa sin datos personales). Se respeta su límite de
  15 consultas de producto por minuto por IP y cada respuesta se guarda en memoria por código. Todo texto que llega pasa
  por `core.textos.limpiar()` y se muestra como texto (nunca como HTML). La foto del producto solo se muestra si su
  dirección es https y de `openfoodfacts.org`; no se descarga ni se guarda. Si la consulta falla, el producto se crea
  igual.
- **Componentes de terceros** (copiados en el repositorio, sin CDN; detalle en `THIRD_PARTY_LICENSES.md`):
  - `@zxing/library` 0.23.0, Apache-2.0: `views/escaner_web/zxing-library-0.23.0.min.js` (archivo `umd/index.min.js`
    del paquete de npm, sin cambios; sha512 del paquete verificado contra el registro de npm) y su licencia en
    `views/escaner_web/LICENSE-zxing-library.txt`.
  - `zxing-cpp` 3.2.2 (Python), Apache-2.0, desde ruedas ya compiladas de PyPI.
  - Datos de Open Food Facts: base de datos ODbL e imágenes CC BY-SA; el crédito aparece donde se muestra la sugerencia.

## Avisos «Cambio guardado» y conexión con la nube (dic-2026)

- El aviso solo dice que algo quedó guardado y, cuando hace falta, qué fue (por ejemplo «Venta registrada»). Nunca muestra
  claves, tokens ni datos personales del cliente.
- Las lecturas a GitHub se reintentan solas (hasta 3 veces, con espera corta y al azar) solo ante fallas pasajeras:
  sin conexión, error 5xx o 429. Un 401/403/404 no se repite. Leer no cambia nada en la nube, así que repetir es seguro.
- Si la conexión se cae, el programa lo avisa una vez y los cambios siguen en el programa hasta que vuelva internet;
  cuando vuelve, también lo avisa.
- El escáner acepta códigos Code 128 aunque no tengan el dígito de control de los EAN (Code 128 trae su propio control);
  los EAN/UPC se siguen revisando. Cada lectura se acepta solo si sale igual en 2 cuadros seguidos.

## Sesión de 12 horas (dic-2026)

- Al ingresar la clave, la sesión queda abierta **12 horas** (`SESION_HORAS` en `core/auth.py`, un solo sitio para
  cambiarla) y sobrevive a recargar la página o cerrar la pestaña. Pasadas las 12 horas se avisa y a la media hora se
  pide la clave de nuevo. También se cierra tras 12 horas sin uso.
- El navegador guarda una *ficha* firmada con HMAC-SHA256 (`core/sesion.py`) en la cookie `sava_sesion_<enlace>`, una
  por negocio. La ficha **no lleva la clave ni su hash**: lleva el enlace del negocio, una huella de la clave (HMAC con el
  secreto del servidor), la hora de entrada y un número al azar. La firma se compara con `hmac.compare_digest` y una
  ficha de más de 600 caracteres ni se lee.
- La ficha de un negocio no abre otro (el enlace va dentro de la firma). Cambiar la clave del negocio invalida todas las
  fichas viejas. «Salir» anula la ficha en el servidor y borra la cookie.
- Cookie con `path=/`, `SameSite=Lax`, `Secure` en https y `max-age` igual a lo que le queda a la sesión. La ficha nunca
  va en la dirección (`?n=` solo elige el negocio) ni en los registros.
- El secreto de firma sale de `SESION_SECRETO` o, si no está, de `GITHUB_TOKEN` (nunca de las claves, para que una ficha
  copiada no sirva para adivinar una clave). Sin secrets (modo de prueba) se usa uno al azar.
- La clave maestra de «Negocios» **no** queda guardada en la cookie: se pide de nuevo al recargar.
- Límite conocido: la lista de fichas anuladas vive en la memoria del servidor; un *Reboot app* la borra. Por eso «Salir»
  también borra la cookie del navegador, y la ficha vence sola a las 12 horas.

## Pasos de cuenta (los hace el dueño de SAVA)

- GitHub → Settings → *Code security*: activar *Dependabot alerts*, *Dependabot security updates*, *Secret scanning* y *Push protection*.
- GitHub → Settings → *Branches*: proteger `main` (pedir *pull request* y que pasen las pruebas).
- Streamlit Cloud → *Settings → Secrets*: revisar que solo estén los secretos que la app usa.
