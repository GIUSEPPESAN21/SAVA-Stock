# Despliegue

La app vive en Streamlit Community Cloud y los datos en un repositorio
**privado** de GitHub (`SAVA-Stock-Database`). La app entra a esa base con un
token que se guarda **solo** en los secrets de Streamlit.

## 1. Repositorio de datos

1. Crear el repositorio privado `GIUSEPPESAN21/SAVA-Stock-Database` con un README
   (la rama `main` debe existir).
2. No hace falta subir nada más: la app crea `SAVA_STOCK_DB.xlsx` la primera vez
   que se guarda algo (por ejemplo, al cargar la demostración).

## 2. Crear el token

1. GitHub → Settings → Developer settings → Personal access tokens →
   **Fine-grained tokens** → *Generate new token*
   (https://github.com/settings/personal-access-tokens/new).
2. Nombre: `sava-stock-demo`. Vencimiento: 1 año (anotar la fecha para renovarlo).
3. Resource owner: `GIUSEPPESAN21`.
4. Repository access: **Only select repositories** → `SAVA-Stock-Database`.
5. Permissions → Repository permissions → **Contents: Read and write**
   (Metadata queda en solo lectura automáticamente).
6. Generar y copiar el token (`github_pat_...`). No se vuelve a mostrar.

El token solo puede leer y escribir ese repositorio de datos: si se filtra,
no da acceso al código ni a otros clientes.

## 3. Crear la app en Streamlit Community Cloud

1. https://share.streamlit.io → **Create app** → *Deploy a public app from GitHub*
   (el repositorio de código `SAVA-Stock` es público; la base `SAVA-Stock-Database` es privada).
2. Repository: `GIUSEPPESAN21/SAVA-Stock`, Branch: `main`, Main file: `app.py`.
3. App URL: `sava-stock` (queda `https://sava-stock.streamlit.app`).
4. Advanced settings → Python 3.12 → **Secrets**: pegar el contenido de
   `.streamlit/secrets.toml.example` con los valores reales
   y `DEMO_PUBLICA = "si"`:

```toml
APP_PASSWORD = "clave-solo-para-la-demo"
MASTER_PASSWORD = "clave-larga-solo-de-sava"   # abre «Negocios» con ?admin=1
GITHUB_TOKEN = "github_pat_..."
GITHUB_REPO = "GIUSEPPESAN21/SAVA-Stock-Database"
GITHUB_BRANCH = "main"
GITHUB_DB_PATH = "SAVA_STOCK_DB.xlsx"
DEMO_PUBLICA = "si"
```

5. Deploy y abrir la app una vez: la demostración se carga sola, se guarda en el repositorio privado
   y se renueva cada día. La clave no aparece en pantalla: la escribe quien hace la demostración.

Si el repositorio de código es privado, Streamlit pide permiso para leer
repositorios privados la primera vez.

## 4. Para un cliente real

No se crea otro repositorio ni otra app. Abra `https://sava-stock.streamlit.app/?admin=1` → «Negocios», escriba nombre,
tipo, color y logo, y entregue el enlace `?n=<enlace>` con su clave (se muestra una sola vez). Sus datos quedan en
`negocios/<enlace>/` del repositorio privado y `DEMO_PUBLICA` no los afecta. Máximo 3 negocios por repositorio de datos.
Pasos completos: `docs/ARQUITECTURA_MULTINEGOCIO.md`.

## Lo que se ve de Streamlit

El programa oculta con CSS los íconos de arriba a la derecha (menú ⋮, compartir, estrella, GitHub, editar).
Lo que pone la plataforma **fuera** del programa no se puede quitar desde el código:

- La insignia de abajo a la derecha con la foto y el enlace del perfil de quien desplegó la app
  (Community Cloud la muestra a todos los visitantes).
- El botón *Manage app*, que solo ve el dueño cuando entra con su cuenta.

Para que no aparezca el perfil personal hay dos caminos: desplegar desde una cuenta de GitHub/Streamlit de la
empresa, o alojar la app fuera de Community Cloud (con costo mensual).

## Suspensión por inactividad

Community Cloud duerme las apps sin visitas. Para clientes con SAVA Care,
agregar la URL al robot que mantiene activas las apps de SAVA
(`tools/despertar_apps.py` en el repositorio `sava-web`).

## Después de cada actualización

Streamlit Cloud trae el código nuevo, pero puede seguir usando en memoria la versión vieja de los módulos ya
cargados (por ejemplo `core/sava.py`). Después de subir cambios a `main`, abra la app → **Manage app** → **⋮** →
**Reboot app**, y revise la pantalla de acceso y una pantalla interna.
