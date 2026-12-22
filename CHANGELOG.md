# Cambios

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
