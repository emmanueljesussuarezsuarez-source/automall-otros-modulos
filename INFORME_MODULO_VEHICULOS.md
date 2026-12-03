# Informe de pruebas del módulo de vehículos

**Fecha:** 27 de noviembre de 2026  
**Sistema probado:** `http://127.0.0.1:5000`  
**Entorno de pruebas:** Python 3.13.7, pytest 9.1.1, Chromium  
**Alcance:** una prueba de aceptación y cuatro pruebas de interfaz ejecutadas contra el sistema local.

## Resumen ejecutivo

Las cinco pruebas finalizaron correctamente: **5 pasaron, 0 fallaron**. En las pruebas de interfaz que comprueban explícitamente errores JavaScript, no se detectaron. Por tanto, no se observó un error en las funciones ejercitadas; esto no demuestra que todas las funciones o escenarios del módulo estén libres de defectos.

| Grupo | Resultado | Duración |
|---|---:|---:|
| Aceptación de vehículos | 1 pasada | 9,57 s |
| Interfaz de vehículos | 4 pasadas | 16,54 s |

## Detalle de las pruebas

### Aceptación: registro, consulta y limpieza

La prueba `test_aceptacion_cp01_01_flujo_completo_vehiculo` completó los siguientes pasos:

1. Abrió el formulario de registro e ingresó datos de prueba del vehículo, documentación, tipo, modelo, propietario, precio, descripción e imagen.
2. Comprobó la notificación de registro exitoso y la redirección al inventario.
3. Buscó el vehículo recién creado y abrió su expediente para validar que se mostrara su placa.
4. Consultó el historial de movimientos y verificó que el registro apareciera allí.
5. Eliminó el vehículo temporal como limpieza de la prueba.

**Resultado: pasada.** El flujo de alta, consulta básica, registro en historial y limpieza funcionó en esta ejecución.

### Interfaz: listado, expediente y galería

`test_ui_vehiculo_lista_detalles_y_galeria` verificó que cargaran el inventario y el acceso a registrar vehículos. Si había vehículos, abrió el expediente y comprobó datos visibles; también intentó abrir la galería si había botones disponibles. La prueba comprobó errores JavaScript de página.

**Resultado: pasada.** Las comprobaciones ejecutadas no detectaron fallos.

### Interfaz: formulario y modales rápidos

`test_ui_vehiculo_registro_y_modales_rapidos` verificó la visibilidad de los campos principales, la obligatoriedad HTML de la placa, la selección en cascada de modelo y marca, y la apertura y cierre de los modales rápidos de modelo, marca y propietario. También comprobó errores JavaScript de página.

**Resultado: pasada.**

### Interfaz: edición e historial

`test_ui_vehiculo_editar_y_historial` abrió el primer formulario de edición disponible y comprobó sus campos y controles de fotos, cuando existía un vehículo editable. Luego comprobó que cargara la tabla de historial. También comprobó errores JavaScript de página.

**Resultado: pasada.** La prueba **no guarda cambios** ni verifica su persistencia.

### Interfaz: vista móvil

`test_ui_vehiculo_responsive_movil` usó un viewport de 375 × 812 píxeles y verificó que fueran visibles el inventario y el campo de placa del formulario.

**Resultado: pasada.** Esto verifica visibilidad básica, no todos los aspectos del diseño adaptable.

## Hallazgos y límites de cobertura

- **Errores observados:** ninguno en los pasos que efectivamente se ejecutaron.
- La galería solo se prueba si el sistema presenta vehículos con fotos disponibles.
- La revisión del formulario de edición depende de que haya un vehículo editable y no envía cambios.
- La prueba de aceptación ejercita el alta y la eliminación de un registro temporal, pero no la modificación de un vehículo existente.
- La prueba móvil no mide desbordamiento horizontal ni revisa todos los controles, modales o tamaños de pantalla.
- Las pruebas no cubren todos los datos inválidos, fallos de carga de imágenes, permisos por rol ni escenarios de concurrencia.

Las condiciones anteriores son límites de lo probado; no son errores confirmados del sistema.

## Recomendaciones

1. Añadir una prueba que edite un vehículo y compruebe el cambio después de recargar la página.
2. Preparar datos de prueba controlados para que las verificaciones de galería y edición siempre tengan registros disponibles.
3. Extender la validación móvil para detectar desbordamientos horizontales y comprobar botones, modales y formularios.
4. Agregar casos negativos para placa duplicada, campos inválidos y carga de imágenes no permitidas, verificando el mensaje que recibe el usuario.

## Registros de ejecución

- [Prueba de aceptación de vehículos](./REGISTRO_ACEPTACION_VEHICULOS.txt)
- [Pruebas de interfaz de vehículos](./REGISTRO_INTERFAZ_VEHICULOS.txt)
