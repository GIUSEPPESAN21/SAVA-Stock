# Cambios

## Tarjeta de SAVA integrada al programa · 1-ene-2027
- La tarjeta «Hecho por SAVA Software» toma fondo, borde, letra y botones de la paleta del programa y es más discreta. Ya no
  lleva grafito, verde de WhatsApp ni degradado de Instagram fijos. El logo va en negro sobre claro y en blanco sobre oscuro.

## La sesión se conserva al recargar · 2027-01-01
- En la nube, al recargar la página se volvía a pedir la clave: Streamlit Community Cloud no le pasa la cookie a la app. Ahora
  la lee el navegador (`views/ficha_navegador.py`) y el servidor la valida con la misma firma. «Salir» la sigue anulando.

## Marca del cliente en su programa · 2027-01-01
- En el enlace de cada cliente, la entrada, el menú y los encabezados llevan su logo (o sus iniciales), su nombre y su
  color. SAVA aparece solo en la tarjeta del pie. Las demos de SAVA siguen igual (`views/marca_cliente.py`).

## Datos de SAVA al día · 2027-01-01
- TikTok (@sava_soft) y YouTube (@savasoftware) llevan a las cuentas vigentes.
- SAVA NFC se presenta como chip con página web y pago Bre-B, sin reseñas de Google.
- Los planes dicen lo mismo en todos los programas: el color y el logo del negocio también vienen en Basic.

## Lema en la portada · 1-ene-2027
- La portada de acceso y «Conoce SAVA» muestran el lema «SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer» en
  lugar de la frase anterior. Los botones y mensajes dicen «visita gratis». Una prueba impide que vuelvan los textos viejos.

## Próxima versión · sesión de 12 horas
- **La sesión dura 12 horas** desde que se ingresa la clave y ya no se pierde al recargar la página, cerrar la pestaña o
  perder la conexión un momento: queda una ficha firmada en una cookie del navegador, una por negocio (detalle en
  `SECURITY.md`). Pasadas las 12 horas sale un aviso y a la media hora se pide la clave otra vez.
- «Salir» cierra la sesión también en el servidor y borra la cookie. Cambiar la clave de un negocio cierra todas sus
  sesiones. La ficha de un negocio no abre otro.
- La portada dice «la sesión queda abierta 12 horas en este equipo». Antes: se cerraba a las 10 horas sin uso y con
  cualquier recarga.

## 1.5.0 · 27-dic-2026
- **«Cambio guardado» en cada guardado**: venta, entrada, ajuste, toma de inventario, precios, productos, caja y ajustes
  dejan un aviso corto («Cambio guardado · Venta registrada»). Sale aunque la pantalla se recargue justo después de
  guardar (antes ese aviso se perdía) y nunca dos veces.
- **Conexión más firme con la base**: las lecturas a GitHub se reintentan solas ante un corte de red o GitHub caído un
  momento. Si la conexión se cae o vuelve, el programa lo avisa una sola vez.
- **Escanear para elegir el producto** en Entrada de mercancía, Ajuste por conteo y Editar producto, y para buscar en
  Existencias: sin buscarlo a mano en la lista.
- El escáner lee también etiquetas Code 128 con números de 8, 12, 13 o 14 dígitos (antes las rechazaba si no tenían el
  dígito de control de un EAN).
- Vender: arriba de los productos sale lo que lleva la cuenta (productos y total). En el celular la cuenta queda abajo.

## 1.4.0 · 26-dic-2026
- **Escáner con la cámara del celular** (sin IA, sin lector): en Vender e Inventario. Lee EAN-13, EAN-8, UPC-A, UPC-E y
  Code 128 en el mismo celular (lector nativo del navegador o @zxing/library 0.23.0, Apache-2.0, copiado en el repositorio)
  y solo envía el número. Plan B: foto del código leída con zxing-cpp; plan C: escribirlo.
- **Crear producto con código de barras** (Inventario): si el código ya existe abre el producto; si no, sugiere nombre,
  presentación y categoría con Open Food Facts (solo se envía el código; 15 consultas/min; crédito ODbL). Nunca impide
  guardar si no lo encuentra.
- **Venta por kilo**: productos con «Se vende: Por kilo» (precio y costo por kilo, stock en gramos). Pesaje en Vender,
  total = precio por kilo × gramos ÷ 1000 redondeado mitad arriba, solo con enteros. Recibos, reportes, PDF y pedido
  muestran «1,25 kg».
  Centro de inventario (salud, kardex, toma y pedido al proveedor) valora los gramos a costo por kilo.
- **Códigos de balanza GS1 Colombia**: 24/29 traen el peso en gramos y 25/26/27 el precio; al escanearlos el producto entra
  con ese peso o precio.
- Códigos con dígito de control GS1 revisado; el mismo producto se reconoce como UPC-A o EAN-13.
- Bases viejas sin la columna `unidad_venta` siguen cargando (todo queda «por unidad»). La plantilla de carga masiva trae
  la columna opcional `unidad_venta`.
- Nuevos módulos iguales en Stock y Basic: `core/codigos.py`, `core/kilo.py`, `core/escaneo.py`, `core/openfoodfacts.py`,
  `core/foto_codigo.py`, `views/escaner.py` y `views/escaner_web/`.

## Colores y tarjeta de SAVA · 2026-12-22
- Colores de SAVA: grafito y un solo azul oscuro (#1D4ED8), sin azules claros. Los colores y el logo de cada negocio no cambian.
- Tarjeta de SAVA nueva: logo oficial en blanco, nombre, lema y botones de WhatsApp e Instagram, con una franja del color del negocio.

## 1.3.0 · 22-dic-2026
- **Varios negocios en el mismo programa**: cada cliente entra por `?n=<enlace>` con su clave, su color, su logo y su propio
  Excel (un catálogo y un archivo por mes). Se crean en «Negocios» (`?admin=1`), sin repositorio nuevo. Ver
  `docs/ARQUITECTURA_MULTINEGOCIO.md`.
- **Protección de los datos**: si GitHub no responde o una parte de la base no se puede leer, el programa se detiene y lo dice;
  nunca abre una base vacía ni guarda encima. Dos negocios que guardan al tiempo se reintentan solos.
- **Acceso**: límite de intentos por navegador con tope por hora, sesión que vence sola y cierre de las sesiones con la
  clave anterior cuando se cambia. La clave de la demo ya no aparece en la portada.
- **Sin tablas tipo Excel**: inventario, ventas, caja, reportes y centro de inventario usan tarjetas; en la toma de
  inventario cada producto tiene su casilla «Contado».
- La tienda general no pide confirmar la mayoría de edad; el estanco sí.

## 1.2.0 · 12-dic-2026
- **Centro de inventario** (exclusivo de SAVA Stock), en el nuevo grupo «Inventario profesional» del menú:
  - Salud del inventario: puntaje de 0 a 100, días de cobertura por producto, qué se agota en 7 días, sobrestock
    (más de 90 días de inventario), productos que se venden a pérdida o con margen bajo (menos de 15 %) y Excel.
  - Kardex por producto: cada entrada, venta, anulación y ajuste con el saldo acumulado y su gráfica.
  - Toma de inventario: se escribe lo contado y el programa crea los ajustes en una sola operación.
  - Precios por categoría: subir o bajar un porcentaje con redondeo, vista previa con margen antes y después.
  - Pedido al proveedor: sugerido según la venta reciente, texto listo para copiar en WhatsApp y Excel.
- Inicio muestra qué productos se agotan en los próximos 7 días.
- Menú agrupado: Día a día, Inventario profesional y Programa.
- Vender avisa cuando la cuenta pide más de lo que hay y no deja cobrar hasta corregirlo.
- «Salir» espera a que terminen de subir los cambios a la nube antes de cerrar la sesión.
- Indicador de guardado con la hora de Colombia («Todo guardado en la nube · 3:49 a. m.»).
- Si una pantalla falla, aparece un aviso claro con botón para reportarlo por WhatsApp.

## 1.1.0 · 9-dic-2026
- Página **Conozca SAVA**: quiénes somos, los tres planes (Basic, Stock y Licencia) con su nivel de funciones,
  tabla comparativa, servicios y contacto. Sin precios: la cotización va por WhatsApp.
- Funciones que SAVA Stock suma sobre Basic: comparativo contra el periodo anterior (flechas en Reportes),
  análisis A-B-C de productos, productos quietos (plata parada en bodega) y ventas en Excel producto por producto.
- Marca «Plan SAVA Stock» en la barra lateral y logo «S · Demo SAVA Stock».
- La demo publicada se rehace sola cuando cambia la versión de sus datos.

## 1.0.0 · 9-dic-2026
- Demo pública de **SAVA Stock · suscripción** con un negocio ficticio («Demo SAVA Stock») y marca de ejemplo
  (vino, crema y oro). Catálogo de ejemplo de un estanco, sin datos, nombres ni marcas de clientes.
- Modo `DEMO_PUBLICA`: clave visible en el acceso, Ajustes y borrado bloqueados, demostración que se renueva
  sola cada día y botón «Quiero SAVA Stock para mi negocio» por WhatsApp.
- Base en el repositorio privado `SAVA-Stock-Database` (`SAVA_STOCK_DB.xlsx`).
