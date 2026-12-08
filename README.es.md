> **Rama experimental: `experimental-ha-2026.12`.** El perfil Local API lee los datos HVAC mediante una única petición `POST /api/v1/hvac` por HTTP en el puerto `3000`, con un intervalo mínimo de 60 segundos. Las escrituras permitidas, siempre sobre una sola zona, cubren consigna, encendido/apagado, modo HVAC anunciado por la API, velocidad del ventilador y temporizador Sleep. Se añaden selectores independientes de etapa de calor y etapa de frío por zona, únicamente cuando la Local API publica los campos de etapa activa y etapas disponibles. Cada escritura envía exclusivamente `systemID`, `zoneID` y uno de los campos `heatstage` o `coldstage`; el valor debe estar dentro de las etapas anunciadas para esa zona. La respuesta se valida para confirmar la zona, la etapa elegida y que el estado `on` no haya cambiado. IAQ, registro del driver, grupos, termostato maestro y cualquier otra escritura siguen bloqueados. No se consultan IAQ ni metadatos del WebServer. Esta rama sirve para pruebas incrementales de la Local API y no sustituye a la integración completa `1.9.1`. La ruta Cloud queda fuera de esta prueba.

# Airzone Control para Home Assistant

> **Rama experimental: `experimental-ha-2026.12`.** Esta variante Local API realiza una lectura `POST /api/v1/hvac` por HTTP en el puerto `3000`, con un intervalo mínimo de 60 segundos. Las únicas escrituras permitidas son `PUT /api/v1/hvac` para modificar `setpoint` de una sola zona existente (con validación de sus límites) y para cambiar `on` entre `0` y `1` en una sola zona. El selector HVAC muestra `Apagado` y los modos que la API de Airzone anuncia como compatibles con cada zona. Seleccionar un modo distinto envía exclusivamente `systemID`, `zoneID`, `mode` y `on=1`, con validación local de la lista de modos admitidos y de la respuesta del WebServer. El selector de velocidad solo permite los valores que la API anuncia para esa zona; la escritura se limita a `systemID`, `zoneID`, `speed` y `on=1`. El selector Sleep está disponible por zona cuando el campo `sleep` existe y admite `0`, `30`, `60` y `90`; se identifica como `Modo Sleep` y utiliza el nombre de la zona para formar su identificador de entidad. Su escritura incluye el estado `on` actual para no cambiar el encendido de la zona. IAQ, registros de driver, grupos, termostato maestro y cualquier otro campo de escritura siguen bloqueados. No consulta IAQ ni metadatos del WebServer. Esta variante sirve exclusivamente para probar comunicación, consignas, encendido/apagado, modo, velocidad del ventilador y temporizador Sleep por zona individual; no sustituye a la integración completa `1.9.1`. La ruta Cloud no forma parte de esta prueba.


Airzone Control es una integración personalizada **no oficial** para Home Assistant orientada a instalaciones Airzone.

Soporta dos modos de conexión:

- **Local API**: el camino recomendado para el control diario de climatización mediante un Airzone Webserver o Aidoo dentro de tu red local.
- **Cloud API**: soporte opcional **solo lectura** para dispositivos que solo aparecen en Airzone Cloud, como medidores de energía cloud y sondas IAQ Wi-Fi.

La integración está pensada para instalaciones con varias zonas, sensores IAQ y, si hace falta, varios equipos Airzone en la misma instancia de Home Assistant.

## Estado Actual

La versión `1.9.1` mejora la fiabilidad, la configuración y la disponibilidad de entidades tanto para Local API como para Cloud API:

- Las entidades Cloud son de solo lectura.
- La escritura Cloud está desactivada.
- Local API puede descubrirse automáticamente mediante Zeroconf o configurarse manualmente por IP.
- Las entradas Cloud pueden solicitar la renovación de credenciales desde Home Assistant.
- La verificación TLS está activada por defecto y puede ajustarse para equipos locales compatibles.
- El registro del driver de integración es opcional y está desactivado por defecto.
- La disponibilidad de cada entidad refleja el estado de la fuente que proporciona sus datos.
- El intervalo de sondeo Cloud por defecto es de `30` segundos.
- La potencia de la pinza Cloud usa la escala correcta en vatios. Las lecturas
  horarias de energía se identifican expresamente y se proporcionan contadores
  acumulativos persistentes separados para las estadísticas de energía de
  Home Assistant.

Configuración mixta recomendada:

- Usa **Local API** para termostatos y sondas IAQ conectadas localmente.
- Añade una entrada **Cloud API** solo para dispositivos que no salen por Local API.
- Usa el perfil Cloud **Complementar Local API** y selecciona exactamente los dispositivos Cloud que quieras publicar.

## Puntos Destacados

- Termostatos por zona local.
- Termostato maestro por sistema.
- Termostatos de grupo opcionales.
- Sensores, selects, switches y botones dinámicos según lo que exponga cada equipo.
- Sondas IAQ: CO2, TVOC, PM2.5, PM10, presión, score/índice y calidad textual cuando está disponible.
- Diagnóstico del webserver: firmware, calidad Wi-Fi, RSSI, canal y conectividad cuando está disponible.
- Medidores de energía Cloud.
- Sondas IAQ Wi-Fi Cloud.
- Varias entradas de configuración, para que Local API y Cloud API puedan convivir sin colisiones de identificadores.
- Diagnósticos de soporte con información de transporte y estado de las fuentes.

## Requisitos

Para Local API:

- Airzone Webserver, Airzone Hub, Aidoo Pro o Aidoo Pro Fancoil con Local API v1.
- Home Assistant debe poder acceder a la IP del equipo.
- Puerto habitual de Local API: `3000`.

Para Cloud API:

- Cuenta de Airzone Cloud.
- Dispositivos Cloud visibles en esa cuenta.
- Acceso a internet desde Home Assistant hacia Airzone Cloud.

Importante: controladoras como Flexa 3 por sí solas pueden no exponer la API REST local. Normalmente necesitas un Webserver/Aidoo para usar Local API.

## Instalación

### HACS

**Importante:** la rama experimental `experimental-ha-2026.12` no es la rama predeterminada; `master` permanece intacta. Para instalar la variante de laboratorio desde HACS, añade `JoC4S/airzone_control-lab` como repositorio personalizado, habilita las versiones preliminares y selecciona la release `1.9.1-lab.11`. No selecciones la versión estable `1.9.1`.

### Manual

Copia la carpeta de la integración en tu configuración de Home Assistant:

```text
config/
  custom_components/
    airzone_control/
      __init__.py
      manifest.json
      config_flow.py
      const.py
      coordinator.py
      airzone_http.py
      coordinator_cloud.py
      climate.py
      sensor.py
      binary_sensor.py
      select.py
      switch.py
      button.py
      translations/
```

Después reinicia Home Assistant.

## Configuración

Añade la integración desde:

**Ajustes -> Dispositivos y servicios -> Añadir integración -> Airzone Control**

El flujo te pedirá elegir el tipo de conexión.

### Local API

Usa este modo para la instalación principal de climatización.

Campos:

- **Host**: IP del Airzone Webserver/Aidoo.
- **Puerto**: normalmente `3000`.

Esta rama utiliza únicamente HTTP en el puerto 3000 y el prefijo fijo `/api/v1`. No detecta prefijos alternativos ni utiliza HTTPS.

La detección automática de la red utiliza una única petición de comprobación al endpoint WebServer. El sondeo cíclico de datos usa exclusivamente una petición POST a HVAC.

### Cloud API

Usa este modo cuando necesites dispositivos que no aparecen por Local API.

Campos:

- Email de Airzone Cloud.
- Contraseña de Airzone Cloud.
- Perfil Cloud.
- Categorías/dispositivos a publicar.

Perfiles Cloud:

- **Usar todos los dispositivos Cloud API**: publica todas las categorías Cloud soportadas.
- **Complementar Local API**: pensado para instalaciones mixtas Local + Cloud. Activa categorías de energía e IAQ y permite elegir dispositivos concretos.
- **Personalizado**: permite elegir categorías y dispositivos manualmente.

Para una instalación Local + Cloud, elige **Complementar Local API** y selecciona solo el medidor Cloud o las sondas IAQ Wi-Fi que realmente quieras. Los perfiles complementario y personalizado requieren seleccionar al menos un dispositivo antes de guardar.

Si Airzone Cloud rechaza unas credenciales que habían funcionado anteriormente, Home Assistant permite renovarlas desde el flujo de reautenticación sin crear una entrada nueva.

## Opciones

Abre:

**Ajustes -> Dispositivos y servicios -> Airzone Control -> Configurar**

Opciones habituales:

- Intervalo de sondeo.
- Grupos lógicos de zonas.
- Perfil Cloud y filtros de categoría/dispositivo en entradas Cloud.
- Verificación TLS para entradas Local API.
- Registro opcional del driver de integración en equipos compatibles.

El intervalo mínimo es de `5` segundos para Local API y `15` segundos para Cloud API. Cloud API mantiene un valor predeterminado de `30` segundos.

Al guardar opciones, la integración se recarga automáticamente.

## Termostatos de Grupo

Los grupos permiten crear una entidad de termostato que controla varias zonas Local API.

UI sencilla:

- Define el nombre del grupo.
- Selecciona las zonas.
- Guarda opciones.

Ejemplo JSON avanzado:

```json
[
  {
    "id": "zona_dia",
    "name": "Zona día",
    "zones": ["1/3", "1/4", "1/5"]
  },
  {
    "id": "zona_noche",
    "name": "Zona noche",
    "zones": ["1/1", "1/2"]
  }
]
```

## Entidades

Local API puede exponer:

- Entidades climate por zona.
- Entidades climate maestras por sistema.
- Entidades climate de grupo.
- Temperatura, consigna, modo, velocidad, temporizador y lamas por zona cuando están disponibles.
- Sensores y switches de sistema.
- Sensores de webserver.
- Sensores IAQ y entidades de ventilación.
- Botones tipo Hotel para encender/apagar todas las zonas cuando están soportados.

Cloud API puede exponer:

- Zonas climate de solo lectura cuando se habilitan.
- Sondas IAQ Cloud.
- Sensores de medidor energético Cloud. Las lecturas por intervalo se muestran
  como valores de la última hora y otros sensores totales persistentes acumulan
  una sola vez cada periodo fechado, por lo que sirven para las estadísticas de
  energía de Home Assistant.
- Datos Cloud ACS/auxiliares cuando están soportados por la integración.

## Diagnósticos

Los archivos generados para soporte omiten datos de configuración e identificadores que no son necesarios para analizar el funcionamiento de la integración. Incluyen información técnica de estado y transporte para facilitar la resolución de incidencias.

Los identificadores internos pueden seguir utilizándose dentro de Home Assistant para mantener entidades y filtros estables, pero no se incluyen en el archivo de soporte cuando no son necesarios para el análisis.

## Limitaciones Conocidas

- Cloud API es solo lectura en esta versión.
- La escritura Cloud está desactivada hasta que pueda validarse con seguridad.
- El sondeo Cloud debe ser conservador. El valor público por defecto es `30` segundos.
- La integración utiliza la fecha del periodo enviada por Airzone al acumular la
  energía de la pinza. Puede perderse un intervalo si Home Assistant y la
  conexión Cloud permanecen indisponibles durante todo ese periodo.
- No todos los equipos Airzone exponen los mismos campos de Local API; las entidades se crean dinámicamente cuando existen datos.

## Solución de Problemas

- **Local API no conecta**: usa la IP del Webserver/Aidoo, no la de la controladora. Revisa puerto `3000`, firewall/VLAN y el endpoint `/webserver`.
- **No aparece descubierto**: añádelo manualmente por IP. La red puede bloquear mDNS.
- **Faltan entidades**: el equipo conectado puede no exponer esos campos.
- **Termostatos duplicados tras añadir Cloud**: usa el perfil Cloud **Complementar Local API** y filtra cuidadosamente los dispositivos Cloud.
- **IAQ o energía Cloud pasan a no disponible**: sube el intervalo de sondeo Cloud y revisa la disponibilidad de Airzone Cloud.

## Compatibilidad

Objetivos Local API conocidos:

- Airzone Webserver / Hub / 5G / Webserver Wi-Fi.
- Aidoo Pro.
- Aidoo Pro Fancoil.

Familias Cloud conocidas que maneja actualmente la integración:

- `az_zone`, `aidoo`, `aidoo_it`
- `az_airqsensor`
- `az_energy_clamp`
- `az_acs`, `aidoo_acs`
- `az_vmc`, `az_relay`, `az_dehumidifier`

## Traducciones

Idiomas incluidos:

- Inglés
- Español
- Catalán
- Francés
- Alemán
- Italiano
- Portugués
- Euskera
- Gallego
- Neerlandés

Algunas cadenas Cloud nuevas pueden aparecer en inglés en idiomas secundarios hasta que se revisen las traducciones nativas.

## Historial de Cambios

Consulta [CHANGELOG.es.md](CHANGELOG.es.md).

## Licencia

[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)
