[Read this in English](CHANGELOG.md)

# Historial de Cambios

## 1.10.1 - Conservación de la consigna objetivo con la zona apagada

Esta versión estable incorpora la corrección de conservación de consigna validada en la instalación real.

### Corregido

- La lectura posterior al apagado ya no sustituye la última consigna objetivo confirmada por el valor alternativo que devuelve la Local API.
- Las lecturas HVAC periódicas completas conservan esa consigna mientras la zona permanece apagada, evitando que una consulta posterior haga retroceder el valor de Home Assistant.
- Al encender una zona se verifican tanto el estado de encendido como la consigna conservada, cuando está disponible. El cambio de OFF a un modo de funcionamiento realiza la misma comprobación.
- Una escritura explícita de consigna con la zona apagada sigue siendo la referencia después de que su propia lectura confirme el valor solicitado.
- Los demás campos de la zona, incluidas las consignas separadas de calefacción y refrigeración, siguen procediendo de la API.

### Validación

- GitHub Actions completado correctamente: compilación Python, pruebas unitarias y validación de manifiestos JSON.
- Verificado en la instalación real: cambio de consigna de 17 a 19 °C, apagado, refresco periódico durante más de 70 segundos, cambio de consigna estando apagado (19 a 18 °C), segundo refresco durante más de 70 segundos y posterior encendido. Home Assistant conservó el estado OFF y la consigna esperada; al volver a encender, Home Assistant y Blueface coincidieron en ON y 18 °C.

## 1.10.0 - Versión estable

Airzone Control (JoC4S) `1.10.0` convierte en versión estable la línea de desarrollo probada.

### Novedades

- Utiliza el nombre visible diferenciado **Airzone Control (JoC4S)** en el manifiesto de la integración y en los metadatos de HACS para distinguir esta variante mantenida del proyecto original. El dominio técnico `airzone_control` permanece sin cambios.
- Mejora la respuesta de las órdenes HVAC en Local API. Las escrituras HVAC pendientes tienen prioridad sobre las lecturas IAQ restantes; se permite terminar la petición IAQ que ya estuviera en curso.
- Después de una escritura HVAC correcta, la actualización inmediata de confirmación consulta únicamente HVAC, sin esperar a las peticiones IAQ de cada sistema.
- Se mantiene el sondeo IAQ periódico y se conservan los últimos valores IAQ válidos cuando un ciclo se aplaza para atender una orden HVAC.
- Añade un slider de sondeo Local API de 5 a 60 segundos, en pasos de 1 segundo. El valor predeterminado sigue siendo 60 segundos; Cloud API mantiene un mínimo de 15 segundos y un valor predeterminado de 30 segundos.
- Conserva los controles HVAC por zona validados, los sensores dinámicos, las entidades select y los perfiles Cloud API de solo lectura.
- Conserva los entity_id y unique_id existentes.

### Limitaciones conocidas

- Cloud API continúa siendo de solo lectura.
- Los sensores AIR de Airzone no están expuestos por el perfil Local API y esta versión no los controla. El soporte mediante Cloud API queda aplazado hasta poder verificar los endpoints y las operaciones admitidas.
- En el WebServer Local API probado (`1.80`, firmware `4.21`), las consultas para distintos identificadores de sistema devolvieron campos de medición IAQ idénticos. No se pueden garantizar lecturas AirQ independientes en esa combinación de equipo y firmware.

### Validación

- GitHub Actions: compilación Python, pruebas del transporte HTTP y validación de manifiestos JSON superadas.
- Instalación y pruebas funcionales en Home Assistant `2026.12.2`; las pruebas manuales en la instalación mostraron una mejora de respuesta de las órdenes HVAC. No se registró una medición cuantitativa de latencia.

## 1.10.1-lab.31 - Conservación del estado de encendido al modificar solo la consigna

### Corregido

- Las lecturas HVAC selectivas de una zona combinan los campos devueltos con los datos almacenados, en lugar de sustituir el registro completo de la zona.
- Una escritura que solo modifica la consigna conserva el estado de encendido previamente confirmado. La respuesta de lectura no puede cambiar el estado climate de Home Assistant a ON por omitir o devolver de forma incoherente el campo `on`.
- Las escrituras explícitas de encendido/modo siguen actualizando el estado de encendido mediante su propia lectura de confirmación.
- Se conservan los demás campos almacenados de la zona y los datos de las otras zonas.

### Validación

- GitHub Actions debe superar la compilación Python, las pruebas unitarias y la validación de manifiestos JSON antes de probar el equipo físico.
- Los cambios rápidos de consigna con la zona apagada deben verificarse en el WebServer Local API y Blueface reales.

## 1.10.1-lab.30 - Confirmación de órdenes mediante lectura HVAC de una sola zona

### Modificado

- Después de un PUT HVAC de una zona, la petición de confirmación utiliza POST /api/v1/hvac con el systemID y zoneID positivos de la zona afectada.
- La respuesta específica se incorpora a la instantánea existente del coordinador; se conservan las demás zonas y los datos de sistema/IAQ almacenados.
- El ciclo periódico de lectura HVAC de todas las zonas y de IAQ no cambia.
- Los registros de depuración incluyen los cuerpos de las peticiones HVAC PUT/POST específicas, los campos relevantes de la zona devuelta y los valores esperados frente a los recibidos.
- Se mantiene la ventana existente de ocho intentos, separados por 500 ms, para las escrituras que requieren confirmación.

### Validación

- GitHub Actions debe superar la compilación Python, las pruebas unitarias y la validación de manifiestos JSON antes de probar el equipo físico.
- La respuesta POST del WebServer y el comportamiento ante cambios rápidos ON/OFF y de consigna todavía deben verificarse en la instalación Local API real.

## 1.10.1-lab.29 - Confirmación de lecturas HVAC antes de publicar el estado

### Corregido

- Las escrituras de consigna, encendido y modo repiten la lectura HVAC inmediata hasta ocho veces, con intervalos de 500 ms.
- El coordinador solo publica la instantánea posterior a la escritura cuando la zona devuelve la consigna, el estado de encendido o el modo solicitados.
- Si el WebServer no confirma el estado solicitado dentro del intervalo de reintentos, la escritura informa de un error de confirmación y se conserva la instantánea anterior del coordinador en lugar de publicar un estado no confirmado.

### Validación

- GitHub Actions debe superar la compilación Python, las pruebas unitarias y la validación de manifiestos JSON antes de probar el equipo físico.
- El comportamiento de los reintentos y el tiempo de actualización de lectura tras escritura del WebServer todavía deben verificarse en la instalación Local API real.

## 1.10.1-lab.28 - Serialización de decisiones de estado con las escrituras HVAC

### Corregido

- Las acciones ON/OFF y de modo de la entidad climate ya no descartan una orden basándose en la instantánea almacenada del coordinador antes de entrar en la cola serializada de órdenes HVAC.
- El coordinador comprueba que la zona existe y que su modo actual es conocido antes de encenderla, una vez terminadas las órdenes anteriores de la cola y actualizada la lectura.
- Las solicitudes repetidas pueden generar una escritura individual idempotente; se mantienen las listas de payloads permitidos y la validación de respuestas.

### Validación

- GitHub Actions debe superar la compilación Python, las pruebas unitarias y la validación de manifiestos JSON antes de probar el equipo físico.
- La secuenciación rápida ON/OFF y la conservación de la consigna al cambiar el estado de encendido todavía deben verificarse con el WebServer Local API desde Home Assistant.

## 1.10.1-lab.27 - Serialización de órdenes HVAC y protección de actualizaciones periódicas

### Modificado

- Serializa los ocho métodos de escritura HVAC de una zona para evitar que las operaciones se solapen, incluida la validación de la respuesta y la actualización de confirmación cuando está solicitada.
- Mantiene cada orden HVAC marcada como pendiente durante toda la operación y aplaza las consultas IAQ adicionales mientras la orden está activa.
- Omite una actualización periódica que comienza mientras hay una orden activa. Si una orden comienza durante una actualización periódica, esta no publica su posible snapshot HVAC obsoleto.
- Conserva el bloqueo de transporte HTTP, los payloads de escritura, los validadores de respuesta y los identificadores de entidades.

### Validación

- La compilación Python, las pruebas mediante `unittest` y la validación de manifiestos JSON deben superarse antes de probar el equipo físico.
- La secuenciación real de órdenes y el comportamiento del estado de climatización todavía deben verificarse con el WebServer Local API desde Home Assistant.

## 1.9.1-lab.26 - Respuesta más rápida a órdenes HVAC

### Modificado

- Las órdenes HVAC PUT se marcan como pendientes antes de esperar al transporte HTTP serializado.
- El sondeo IAQ periódico deja de iniciar nuevas consultas mientras haya una orden HVAC pendiente; se permite terminar la petición IAQ que ya estuviera en curso. Si se aplaza un ciclo IAQ a mitad, se conservan los últimos valores válidos y no se marcan como no disponibles.
- La confirmación posterior a una escritura realiza ahora una actualización exclusivamente HVAC y refresca las entidades de climatización sin esperar las tres consultas IAQ por sistema.
- Las actualizaciones periódicas completas siguen recogiendo los datos IAQ como hasta ahora.
- Se conservan las validaciones de escritura, los payloads, los identificadores de entidades, el transporte HTTP serializado y el comportamiento Cloud API.

### Validación

- La validación de GitHub Actions comprueba la compilación Python, las pruebas del transporte HTTP y los manifiestos JSON.
- Los tiempos de respuesta del WebServer físico y la latencia real de las órdenes todavía deben probarse desde Home Assistant.

## 1.9.1-lab.25 - Slider de intervalo de sondeo Local API

### Modificado

- Se sustituye el campo numérico del intervalo Local API por un slider de 5 a 60 segundos, en pasos de 1 segundo.
- Se mantiene el intervalo predeterminado Local API en 60 segundos.
- El rango de 5–60 segundos se aplica tanto en el formulario de opciones como en el coordinador Local.
- La configuración y el comportamiento del coordinador Cloud API permanecen sin cambios.
- Se mantienen el flujo de peticiones secuenciales y los endpoints y payloads HVAC/IAQ existentes.

### Validación

- La validación automática debe superarse antes de probarlo con el WebServer físico.
- El ajuste de 5 segundos es un límite para pruebas, no una recomendación de funcionamiento permanente.

## 1.9.1-lab.24 - Prueba de sondeo Local API a 30 segundos

### Modificado

- Se reduce de 60 a 30 segundos el intervalo mínimo configurable de sondeo Local API.
- Se conserva el intervalo predeterminado de Local API en 60 segundos; para la prueba hay que seleccionar manualmente 30 segundos en las opciones de la integración.
- Los intervalos mínimo y predeterminado de Cloud API no cambian.
- Se mantienen el flujo de peticiones secuenciales y los endpoints y payloads HVAC/IAQ existentes.

### Validación pendiente en el WebServer real

- Probar el intervalo de 30 segundos y observar tiempos de respuesta, errores HTTP, errores del WebServer (incluido C-02) y disponibilidad de las entidades en Home Assistant.
- No reducir más el intervalo hasta completar la prueba a 30 segundos.

## 1.9.1 - Versión estable

Esta versión convierte en versión estable `1.9.1` la línea de desarrollo probada de Airzone Control.

### Funcionalidad incluida

- Compatibilidad Local API con Airzone WebServer/Aidoo, incluidos datos HVAC de varios sistemas y entidades de climatización por zona.
- Operaciones HVAC limitadas a una sola zona para consigna, encendido, modo anunciado, velocidad del ventilador, temporizador Sleep, etapas de calor/frío y Eco-Adapt, con validación de respuesta o lectura posterior cuando está implementada.
- Sensores y selectores dinámicos según las capacidades publicadas por el equipo. Antihielo se mantiene como estado de solo lectura.
- Perfiles Cloud API de solo lectura para dispositivos compatibles de climatización, IAQ, energía y funciones auxiliares.
- Diagnóstico de respuestas IAQ por sistema, conservando el mecanismo existente de protección de datos.
- Se mantienen los identificadores de entidades y los unique_id existentes durante esta línea de versiones.

### Validación y limitaciones conocidas

- La compilación Python, las pruebas del transporte HTTP y la validación de los manifiestos JSON superaron el workflow de GitHub Actions para el commit de origen de esta release.
- La integración se instaló y probó en Home Assistant `2026.12.2`.
- En el WebServer Local API probado (`1.80`, firmware `4.21`), las consultas GET y POST directas para los sistemas 1, 2 y 3 devolvieron campos de medición IAQ idénticos, también al indicar `iaqsensorID` 0 o 1. El mismo comportamiento apareció en las respuestas originales capturadas por la integración. Se documenta como una limitación del WebServer/equipo: no se pueden garantizar lecturas IAQ independientes en esta combinación.
- Cloud API continúa siendo de solo lectura. Las capacidades Local API varían según el modelo y firmware del WebServer/Aidoo.

## 1.9.1-lab.23 - Diagnóstico de respuestas IAQ por sistema

### Añadido

- Los diagnósticos de soporte incluyen ahora la respuesta IAQ decodificada de cada petición individual por sistema, capturada antes de normalizar la respuesta y asociarla en el coordinador.
- Se registran los identificadores de petición y las respuestas de cada sistema sin cambiar el método HTTP, los parámetros, el orden de sondeo ni los identificadores de las entidades IAQ.
- Se mantiene la redacción de nombres y otros campos identificativos mediante el mecanismo de privacidad existente en los diagnósticos.

### Validación pendiente en la instalación real

- Comparar las respuestas originales de los sistemas 1, 2 y 3 con los registros IAQ normalizados para determinar dónde se originan las lecturas idénticas.

## 1.9.1-lab.22 - Selección del AirQ por sistema

### Corregido

- La lectura local IAQ utiliza ahora `POST /api/v1/iaq` con el `systemID` de cada sistema y `iaqsensorID: 0` para que el Webserver resuelva el AirQ asociado.
- Se permite el identificador de sonda cero únicamente cuando el `systemID` es positivo.
- La petición global `systemID: 0, iaqsensorID: 0` continúa bloqueada.
- Se mantienen los datos IAQ separados por los identificadores reales devueltos por el Webserver.
- No se modifica el sensor HVAC de zona `aq_quality` ni los identificadores únicos de las entidades.

### Validación pendiente en instalación real

- Comprobar que los sistemas 1, 2 y 3 entregan las lecturas de sus respectivos AirQ.
- Confirmar que el sondeo periódico no provoca errores de comunicación en el Webserver.

## 1.9.1-lab.21 - Lectura IAQ individual por sistema

### Corregido

- Se cambia la consulta local de las sondas AirQ de `GET /api/v1/iaq` a peticiones `POST /api/v1/iaq` individuales por sistema y sonda.
- Cada petición envía exclusivamente los identificadores positivos `systemID` e `iaqsensorID`.
- Se mantiene deshabilitada la petición global `systemID: 0, iaqsensorID: 0`.
- Los datos continúan almacenándose de forma independiente por pareja de identificadores. El sensor HVAC de zona `aq_quality` no se modifica.

### Validación pendiente en instalación real

- Comprobar que los AirQ de los sistemas 1, 2 y 3 entregan sus propias lecturas.
- Confirmar que el sondeo periódico no provoca errores de comunicación en el Webserver.

## 1.9.1-lab.20 - Nombres diferenciados para la calidad del aire

### Corregido

- Se diferencian los nombres visibles de calidad del aire de zona (aq_quality), índice IAQ del AirQ (iaq_index) y calidad textual del AirQ (air_quality_text).
- Se mantienen sin cambios las claves internas, los identificadores únicos, las fuentes de datos y el comportamiento de lectura.

# Historial de Cambios

## 1.9.1-lab.19 - Parámetros de ionización

### Añadido

- Selector «Modo de ionización» por zona cuando el HVAC del Webserver devuelve `aq_mode` con un valor reconocido: 0 Apagada, 1 Encendida o 2 Automática.
- Sensores numéricos de los umbrales inferior y superior de ionización cuando el HVAC devuelve `aq_thrlow` y `aq_thrhigh`.
- La escritura del modo envía exclusivamente `systemID`, `zoneID` y `aq_mode` mediante `PUT /api/v1/hvac`. Una lectura HVAC posterior verifica el valor solicitado y que no cambie el encendido de la zona.

### Nota

- Los umbrales se exponen solo como sensores de lectura: la documentación consultada define su tipo entero, pero no especifica aquí un rango de ajuste seguro.
- El selector no se crea si la zona no publica `aq_mode` o devuelve un código no reconocido. La calidad del aire `aq_quality` y los datos de las sondas `/iaq` siguen siendo entidades distintas.

## 1.9.1-lab.18 - Antihielo solo como estado de lectura

### Corregido

- Se elimina el interruptor experimental de Antihielo porque el Webserver respondió HTTP 200 al PUT, pero la lectura HVAC posterior confirmó que el campo no había cambiado.
- Se retira `antifreeze` de la lista de escrituras permitidas. El parámetro no figura entre los campos PUT documentados por la Local API.
- Se conserva el sensor binario por zona y pasa a llamarse `Estado de protección antihielo`.
- El perfil Local de laboratorio deja de cargar la plataforma Switch, que solo se había habilitado para el intento de escritura de Antihielo.

### Nota

- El estado Antihielo continúa siendo de solo lectura por la Local API documentada. No se ofrece un control desde Home Assistant hasta disponer de una vía de escritura compatible y verificable.

## 1.9.1-lab.17 - Control de Antihielo por zona

### Añadido

- Interruptor independiente «Protección antihielo» para cada zona que publique el campo `antifreeze`.
- El interruptor envía exclusivamente `systemID`, `zoneID` y `antifreeze` (0/1) mediante `PUT /api/v1/hvac`.
- Tras el acuse de recibo, se realiza una nueva lectura HVAC para comprobar el estado solicitado y que el estado de encendido de la zona no haya cambiado.
- En el perfil local experimental, la plataforma Switch solo publica este control; los demás interruptores de sistema continúan deshabilitados.

### Validación pendiente

- La escritura de `antifreeze` está implementada en un binding comunitario de openHAB, pero no aparece en la tabla de parámetros PUT del manual oficial de Local API consultado. Debe validarse en el Webserver real antes de considerarla confirmada.

## 1.9.1-lab.16 - Lectura local de IAQ y estado CAI

### Añadido

- Lectura de sondas IAQ locales mediante `GET /api/v1/iaq`, con los parámetros numéricos `systemid` e `iaqsensorid`.
- El sondeo se limita al endpoint IAQ y a identificadores positivos; no habilita GET genérico ni escrituras IAQ.
- Se consultan los identificadores de sonda declarados por `num_airqsensors`. Si el Webserver no publica ese recuento, se prueba únicamente el identificador de sonda 1.
- Se admiten respuestas IAQ en formato `data`, `systems`, lista o registro directo.
- Las entidades IAQ se incorporan también cuando una lectura posterior descubre la sonda, sin exigir recargar la integración.
- Se expone `iaq_mode_vent` como código numérico; no se traducen sus valores mientras no se verifique su enumeración.

### Corregido

- El sensor de zona `aq_quality` muestra `Bueno` cuando el valor recibido es `1`. Los demás códigos se mantienen como valor numérico hasta verificar su correspondencia.

### Validación pendiente

- La lectura IAQ debe probarse con el Webserver real. La ruta y los parámetros se basan en ejemplos comunitarios de la Local API; no se da por confirmada la compatibilidad con todos los firmwares.

## 1.9.1-lab.15 - Traducción de estados Eco-Adapt y unidad de temperatura

### Corregido

- El sensor Eco-Adapt transforma los valores internos `off`, `manual`, `a`, `a_p` y `a_pp` en los estados visibles Apagado, Manual, Eco, Eco+ y Eco++.
- El nombre del sensor Eco-Adapt pasa a ser `Modo Eco-Adapt`.
- El sensor `units` pasa a identificarse como `Unidad de temperatura`; su estado sigue indicando °C o °F.

## 1.9.1-lab.14 - Corrección de la ruta de escritura Eco-Adapt

### Corregido

- La capa HTTP central incorpora Eco-Adapt a su lista estricta de escrituras permitidas.
- El payload admitido contiene exactamente `systemID`, `zoneID` y `eco_adapt`; cualquier campo adicional continúa rechazándose.
- Se comprueba que la zona existe, publica `eco_adapt` y tiene un estado de encendido válido antes de permitir el PUT.
- Se mantiene la lectura HVAC posterior para verificar el valor escrito y que el estado `on` no haya cambiado.

### Nota de prueba

- La versión `lab.13` incorporaba el selector y su método específico, pero la capa HTTP central bloqueaba el payload antes de enviarlo. Esta versión corrige esa omisión.
- La compatibilidad real de la escritura con el WebServer sigue pendiente de validación tras superar el bloqueo local.

## 1.9.1-lab.13 - Selector Eco-Adapt por zona

### Añadido

- Selector independiente de Eco-Adapt por zona cuando la Local API expone el campo `eco_adapt`.
- Opciones disponibles: Apagado, Manual, Eco, Eco+ y Eco++.
- Escritura mediante `PUT /api/v1/hvac` con los campos exactos `systemID`, `zoneID` y `eco_adapt`.
- La operación no envía el campo `on` ni modifica el modo HVAC o la etapa de control.
- Tras el acuse de recibo del PUT, una nueva lectura HVAC comprueba el valor aplicado y que el estado de encendido no haya cambiado.
- Los valores de escritura se limitan a `off`, `manual`, `a`, `a_p` y `a_pp`.

### Validación pendiente

- La escritura Eco-Adapt se basa en pruebas comunitarias de la Local API y debe verificarse en el WebServer real de cada instalación compatible.
- No se repite automáticamente una escritura si la lectura posterior no confirma el valor solicitado.

## 1.9.1-lab.12 - Confirmación de etapas y nombres de entidades

### Corregido

- Compatibilidad con los nombres documentados por Airzone en minúsculas: `heatstage`, `coldstage`, `heatstages` y `coldstages`, manteniendo compatibilidad con los nombres camelCase observados en algunos payloads.
- El selector de etapas utiliza los nombres traducidos `Etapa de calor` y `Etapa de frío`, en lugar de mostrar únicamente el nombre de la zona.
- El sensor del valor Sleep utiliza la etiqueta `Temporizador Sleep`.
- La confirmación de una etapa ya no depende de que la respuesta inmediata del PUT contenga una estructura concreta. Tras el acuse de recibo, se realiza una nueva lectura POST de HVAC y se comprueba la etapa aplicada y la conservación del estado `on`.
- Si la lectura posterior no confirma el cambio, Home Assistant informa de que no se ha podido verificar la escritura; no se repite automáticamente el PUT.

### Validación pendiente

- La corrección debe probarse en el WebServer real antes de considerar validada la escritura de etapas.

## 1.9.1-lab.11 - Etapas de control por zona

### Añadido

- Selectores independientes de etapa de calor y etapa de frío por zona.
- Estados disponibles: Aire, Radiante y Combinado, limitados por las capacidades anunciadas por la Local API.
- Escrituras individuales mediante `heatstage` o `coldstage`, sin incluir ni modificar el estado `on`.
- Validación de la zona, capacidad disponible, etapa solicitada, respuesta del WebServer y conservación del estado de encendido.

### Limitaciones

- Solo se crean los selectores cuando la zona publica los campos de etapa activa y etapas disponibles.
- El modo HVAC (Calor/Frío) y las etapas de control son controles independientes.
- La escritura todavía requiere validación en el WebServer real.

## 1.9.1-lab.10 - Nombre de las entidades Sleep

### Corregido

- El selector Sleep utiliza un nombre de entidad traducible: `Modo Sleep`.
- Home Assistant combina el nombre de la zona con la función, generando identificadores del tipo `select.nombre_zona_sleep_mode`.
- Migración automática de los identificadores antiguos generados por la integración, únicamente cuando no han sido personalizados por el usuario y el nuevo identificador está libre.
- Se conserva el identificador único interno y no se modifica la lógica de escritura Sleep.

## 1.9.1-lab.9 - Control Sleep por zona

### Añadido

- Selector Sleep individual en todas las zonas que exponen el campo `sleep`.
- Opciones permitidas: apagado, 30, 60 y 90 minutos.
- Escritura estrictamente limitada a `systemID`, `zoneID`, `on` y `sleep`.
- El valor de `on` se toma del último estado recibido y debe coincidir con el estado actual de la zona; la operación no solicita encenderla ni apagarla.
- Validación de la zona y confirmación de los campos `sleep` y `on` en la respuesta del WebServer.

## 1.9.1 - 2026-09-15

### Añadido

- Sensores acumulativos persistentes de energía importada y devuelta para la
  pinza energética Cloud, incluidos los contadores por fase.

### Corregido

- Los campos de energía por intervalo de Airzone se identifican ahora como
  lecturas de la última hora y no como contadores totales, evitando estadísticas
  negativas incorrectas.
- Los campos de potencia de la pinza usan ahora vatios, de acuerdo con los
  valores entregados por la API Cloud.

## 1.9.0 - 2026-08-01

### Añadido

- Descubrimiento automático de controladores Local API mediante Zeroconf, manteniendo disponible la configuración manual por IP.
- Flujo de reautenticación para renovar las credenciales de entradas Cloud API.
- Opción de verificación TLS para conexiones Local API; permanece activada por defecto.
- Opción independiente para registrar el driver de integración en equipos compatibles; permanece desactivada por defecto.
- Información adicional de transporte y estado de las distintas fuentes en los diagnósticos de soporte.

### Cambiado

- Las conexiones HTTP reutilizan la sesión administrada por Home Assistant y se integran con el ciclo de vida actual de las entradas de configuración.
- La disponibilidad de las entidades refleja el estado de su fuente concreta: climatización, IAQ, webserver o dispositivo Cloud.
- El descubrimiento de instalaciones Cloud admite resultados paginados.
- Los perfiles Cloud `complement_local` y `custom` requieren seleccionar al menos un dispositivo antes de guardar.
- El intervalo mínimo configurable es de `5` segundos para Local API y `15` segundos para Cloud API; el valor Cloud por defecto continúa siendo `30` segundos.
- Las entidades opcionales solo se crean cuando el equipo publica el campo correspondiente.
- Los estados de modo, velocidad y calidad de aire utilizan identificadores estables y traducciones de Home Assistant.
- El idioma de respaldo para traducciones no disponibles pasa a ser inglés.
- Se han ajustado las clases de estado de los contadores energéticos Cloud según el significado de cada campo.
- El interruptor de sistema enciende o apaga todas sus zonas y el modo «seguir zona maestra» recupera su último estado tras reiniciar.

### Corregido

- Cálculo del estado de actividad de los termostatos de zona, sistema y grupo usando la demanda real publicada por el equipo.
- Manejo de valores numéricos válidos iguales a cero en sensores y datos Cloud.
- Conservación del último estado válido sin presentar como disponibles las fuentes cuya actualización haya fallado.
- Validación de grupos lógicos, referencias de zona e identificadores duplicados antes de guardar opciones.
- Evitadas tareas duplicadas al sincronizar zonas con la zona maestra.
- Mejorada la selección del método de transporte y el refresco periódico de metadatos del equipo.
- Corregidos los patrones de descubrimiento Zeroconf del manifiesto.

### Notas

- Cloud API continúa siendo de solo lectura.
- Los archivos generados para soporte omiten datos de configuración e identificadores que no son necesarios para analizar el funcionamiento de la integración.
- Se ha simplificado el registro de respuestas HTTP para conservar únicamente la información necesaria para diagnosticar errores.

## 1.8.0 - 2026-05-05

### Añadido

- Primera fase pública de Cloud API.
- Nuevo flujo de configuración Cloud API con autenticación por email/contraseña.
- Perfiles Cloud:
  - `full`: publica todas las categorías Cloud soportadas.
  - `complement_local`: complementa una entrada Local API existente con dispositivos solo disponibles en Cloud.
  - `custom`: permite elegir manualmente categorías y dispositivos Cloud.
- Filtros de categorías Cloud:
  - `climate_zones`
  - `energy`
  - `iaq`
  - `acs`
  - `aux`
- Selección de dispositivos Cloud por `cloud_device_id` estable.
- Soporte de medidor energético Cloud `az_energy_clamp`.
- Soporte de sonda IAQ Cloud `az_airqsensor`.
- Mapeo IAQ Cloud para CO2, TVOC, presión, PM1.0, PM2.5, PM10, IAQ score y calidad textual.
- Mapeo de medidor energético Cloud para energía importada/devuelta, energía por fase, potencia, corriente y tensión.
- Entidades climate Cloud de solo lectura cuando se habilitan las zonas Cloud.
- Opción para incluir u ocultar sondas IAQ vinculadas a sistemas/zonas Cloud.
- Soporte para ejecutar entradas Local API y Cloud API juntas sin colisiones de `unique_id`.

### Cambiado

- Las entradas Cloud usan por defecto un intervalo conservador de `30` segundos.
- Las entradas Cloud complementarias ya no exponen el dispositivo webserver Cloud cuando las zonas climate están deshabilitadas, evitando duplicados de Webserver/Flexa.
- Las sondas IAQ Cloud y el medidor energético Cloud conservan el último estado válido cuando una lectura puntual Cloud falla o llega incompleta.
- La selección de dispositivos Cloud ya no viene preseleccionada por defecto en perfiles complementario/personalizado.
- Si la selección de dispositivos Cloud queda vacía en perfiles complementario/personalizado, esa entrada no publica dispositivos Cloud.
- Los modelos de dispositivo para zonas/sistemas Cloud ya no aparecen como modelos de Local API.
- Los diagnósticos redactan email e identificadores Cloud de usuario, instalación, webserver y dispositivo.
- Los identificadores Cloud ya no se exponen como atributos de entidad en sensores IAQ y de medidor energético.
- Los archivos de traducción incluyen todas las claves nuevas de Cloud config/options; algunos idiomas secundarios pueden usar texto inglés como fallback hasta su revisión.

### Corregido

- Recuperado el sensor binario `open_window` cuando la Local API lo expone.
- El sensor binario de ventilación IAQ usa primero los campos explícitos `needs_ventilation` / `need_ventilation` antes de caer a la heurística por CO2.
- El modo Cloud complementario puede publicar dispositivos de energía/IAQ sin crear termostatos ni webserver duplicados.

### Notas

- La escritura Cloud está desactivada intencionadamente en esta versión.
- No se crean entidades `select`, `switch` ni `button` para entradas Cloud.
- La clasificación de algunos campos del medidor Cloud para Energy Dashboard puede cambiar cuando se confirme si ciertos contadores Airzone se reinician por periodo.

## 1.7.0 - 2026-04-12

### Añadido

- Capa de compatibilidad con la Local API para esquemas y prefijos Airzone más recientes.
- Sensores de sistema: `energy_consump`, `energy_produced`, `power_gen_heat`, `consumption_ue`.
- Sensores de zona: `battery`, `coverage`, `sleep`, `aq_quality`, `acs_temp`, `acs_setpoint`.
- Selects de zona: `sleep`, `slats_vertical`, `slats_horizontal`, `slats_vswing`, `slats_hswing`, `erv_mode`.
- Sensores binarios: `battery_low`, `antifreeze`.
- Switches ACS/DHW: `acs_power`, `acs_powerful`.
- Traducciones en español e inglés para las nuevas entidades.

### Cambiado

- Los datos de sistema se pueblan ahora en el coordinator y se exponen mediante `get_system()`.
- La detección de versión usa ahora `POST /version`.
- Se intenta registrar el driver mediante `/integration` de forma prudente cuando el equipo lo soporta.
- Las nuevas entidades se crean dinámicamente solo cuando el hardware expone los campos necesarios.

## 1.6.2 - 2025-12-31

### Añadido

- Descarga de diagnósticos desde la página del dispositivo.
- Atributos de depuración `systemID`, `zoneID` y `group_id` cuando aplica.
- Más información de dispositivo cuando la API la proporciona, incluyendo número de serie y versión de firmware.
- Descripciones de error legibles.
- Restaurados los metadatos de estadísticas a largo plazo para sensores normales e IAQ.

### Corregido

- El termostato maestro muestra ON cuando al menos una zona está encendida.
- Cambiar la consigna del maestro ya no enciende zonas.
- Los botones Hotel son más fiables.
- Se evitan errores del bucle de actualización cuando una entidad no tiene `zone_id`.

## 1.6.1 - 2025-12-21

### Corregido

- Modo Global alineado con el comportamiento de la app Airzone.
- Stop/Apagado aplica el modo Stop global y fuerza todas las zonas a apagado.
- Calor/Frío/Ventilación/Seco/Auto cambia solo el modo global sin encender zonas.
- La UI de zona muestra solo opciones válidas cuando el Modo Global está en Stop.

## 1.6.0

- Añadidos termostatos por zona, termostato maestro, termostatos de grupo y entidades extra según instalación.

## 1.5.1

- Actualización de internacionalización y nuevos idiomas.

## 1.5.0

- Añadidos selects por zona, selector de Modo Global, sensores del Webserver y botones Hotel.

