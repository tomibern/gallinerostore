# Producción: Netlify para la web, Fly.io para la API, Neon y Cloudflare R2

El discovery dejaba abiertas varias opciones para la fase de deploy. Elegimos:

| Pieza | Servicio | Región |
|---|---|---|
| Web (Next) | Netlify, plan gratuito | CDN global; las funciones de Next en la región por defecto |
| API | Fly.io, una máquina `shared-cpu-1x` de 512 MB siempre encendida | `gru` (San Pablo) |
| Base | Neon, plan gratuito | `aws-sa-east-1` (San Pablo) |
| Fotos | Cloudflare R2, plan gratuito, con un dominio público para el bucket | Automática |

La API y la base quedan en la misma región, la más cercana a Argentina que tienen los dos. La máquina de la API no se apaga (`min_machines_running = 1`): así nadie espera el arranque en frío. Esto cierra la decisión que el discovery dejaba para esta fase. Cuesta unos pocos USD por mes (a verificar con la factura del primer mes).

Las migraciones corren en el `release_command` de Fly: con la imagen nueva y antes de cambiar la máquina. Si fallan, el deploy se corta y sigue la versión anterior.

El deploy lo hace GitHub Actions cuando la CI de `main` termina en verde: primero la API (con sus migraciones) y después la web. Así la web nueva nunca llama a una API vieja.

## Considered Options

- **Cloud Run con una instancia mínima**: hace lo mismo, pero el registro de imágenes, la cuenta de servicio y los permisos de GCP suman mucha configuración para una sola máquina.
- **Railway**: es simple, pero no tiene región en Sudamérica.
- **Supabase para la base y las fotos**: un solo proveedor, pero el plan gratuito pausa el proyecto tras una semana sin uso, y su almacenamiento S3 está pensado para usarse con su SDK.
- **Deploy de la web con la integración Git de Netlify**: Netlify publicaría en cada push sin esperar la CI ni el deploy de la API.

## Consequences

- `fly.toml` y `apps/web/netlify.toml` son del núcleo: no nombran la app ni el sitio. Esos datos de cada cliente van en variables y secrets de GitHub (`docs/deploy.md`).
- La conexión a Neon va al endpoint directo, no al pooler: PgBouncer en modo transacción rompe los prepared statements de asyncpg.
- El workflow de deploy no hace nada hasta que el dueño pone `DEPLOY_ENABLED=true` en las variables del repo, así un fork recién creado no falla en cada push.
- Backups: un job semanal de GitHub Actions hace `pg_dump` y lo guarda como artifact por 90 días. Las fotos no tienen backup: R2 ya las replica, y si se pierde una se vuelve a subir desde el admin.
