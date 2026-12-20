[Read this in English](CHANGELOG.md)

# Historial de Cambios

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
