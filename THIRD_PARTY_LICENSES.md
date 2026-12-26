# Licencias de terceros

Componentes de otros autores que vienen dentro de este repositorio o que instala `requirements.txt` para las funciones de
código de barras. Ninguno se carga desde internet al usar la app.

| Componente | Versión | Licencia | Dónde está | De dónde salió |
|---|---|---|---|---|
| @zxing/library (zxing-js) | 0.23.0 | Apache-2.0 | `views/escaner_web/zxing-library-0.23.0.min.js` (licencia completa en `views/escaner_web/LICENSE-zxing-library.txt`) | `umd/index.min.js` del paquete https://registry.npmjs.org/@zxing/library/-/library-0.23.0.tgz, sin cambios salvo el comentario de licencia al inicio. sha512 del paquete = el que publica npm. El paquete no trae archivo NOTICE. |
| zxing-cpp (Python) | 3.2.2 | Apache-2.0 | se instala con `requirements.txt` | Ruedas compiladas de PyPI (https://pypi.org/project/zxing-cpp/) |
| Open Food Facts (datos) | — | Base de datos: ODbL 1.0 · contenido: DbCL · imágenes: CC BY-SA | se consulta en vivo, no se copia | https://world.openfoodfacts.org — el crédito «Datos: Open Food Facts (ODbL)» aparece donde se muestra la sugerencia |

Copyright de @zxing/library y zxing-cpp: los autores de ZXing y sus colaboradores, bajo la Licencia Apache, versión 2.0
(https://www.apache.org/licenses/LICENSE-2.0).
