# Changelog

Versiones del núcleo del catálogo (`apps/`, `packages/`, `scripts/` y la infraestructura). Siguen [versionado semántico](https://semver.org/lang/es/): un cambio que obliga a tocar `config/`, `brand/` o los datos de un cliente es una versión mayor. Cada versión dice qué hay que hacer al actualizar un cliente (`docs/new-client.md`).

## [1.0.0] - 2026-12-03

Primera versión completa: el MVP del discovery.

### Tienda

- Home con destacados y carruseles configurables, listado por sección (stock y a pedido) con filtros, búsqueda y paginado, y detalle del producto con galería, talles e historia.
- Consulta por WhatsApp o Instagram con el mensaje prearmado por talle y canal.
- «Cómo comprar», preguntas frecuentes, sitemap y título y descripción por página.
- Registro anónimo de visitas y consultas, sin cookies ni datos personales.

### Panel admin

- Login con sesión por dispositivo, recuperación y cambio de contraseña por email, y bloqueo tras varios intentos fallidos.
- Productos: alta, edición, precio desde el listado, estados (borrador, publicado, oculto, archivado), duplicar, borrar borradores, fotos desde la cámara o la galería (también HEIC), historia y destacados con orden.
- Contenido y ajustes: contacto, mensajes prearmados, aviso de encargue, «Cómo comprar», preguntas frecuentes y fotos de la home.
- Métricas: visitas, consultas, tasa de consulta, canales, origen del tráfico y ranking de productos, sin contar las visitas del admin.

### Sistema

- Núcleo genérico: lo del cliente vive en `config/`, `brand/` y la base. `make setup` arma una tienda nueva.
- Deploy a Fly.io (API) y Netlify (web) cuando la CI de `main` termina en verde, con las migraciones en cada deploy y un backup semanal de la base (`docs/deploy.md`).

### Al actualizar

Nada: es la primera versión.
