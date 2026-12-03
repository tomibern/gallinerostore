# Deploy a producción

Cómo se publica la tienda: Netlify para la web, Fly.io para la API, Neon para la base y Cloudflare R2 para las fotos. El porqué está en el ADR 0009. Una vez configurado, cada merge a `main` con la CI en verde despliega solo: primero la API con sus migraciones y después la web (`.github/workflows/deploy.yml`).

Las cuentas y el dominio son del dueño. Los pasos 1 a 6 se hacen una sola vez por cliente.

## 1. Base de datos (Neon)

1. Crear un proyecto en la región **AWS São Paulo (`aws-sa-east-1`)**, con Postgres 17.
2. Copiar la cadena de conexión **directa** (sin `-pooler` en el host). El pooler rompe asyncpg.
3. Armar las dos URLs que se usan más abajo:
   - Para la API: `postgresql+asyncpg://USUARIO:CLAVE@HOST/BASE?ssl=require`
   - Para el backup: `postgresql://USUARIO:CLAVE@HOST/BASE?sslmode=require`

## 2. Fotos (Cloudflare R2)

1. Crear un bucket llamado `media`.
2. En el bucket, **Settings → Custom Domains**: conectar un subdominio (por ejemplo `fotos.<dominio>`). Las fotos son públicas.
3. Crear un **API token de R2** con permiso *Object Read & Write* solo sobre ese bucket. Anotar el Access Key ID, el Secret y el endpoint (`https://<account-id>.r2.cloudflarestorage.com`).

## 3. Emails (cualquier proveedor SMTP)

El panel manda emails para recuperar la contraseña y para la invitación del admin. Sirve cualquier proveedor con SMTP (Brevo, Resend, Postmark, etc.). Hay que verificar el dominio del remitente que figura en `config/store.toml` (`[email] from_address`). Anotar host, usuario y clave. Por defecto se usa el puerto 587 con STARTTLS; si el proveedor usa el 465, cambiar `SMTP_PORT` y `SMTP_SECURITY = "ssl"` en `fly.toml`.

## 4. API (Fly.io)

Con [`flyctl`](https://fly.io/docs/flyctl/install/) instalado y la sesión iniciada:

```bash
fly apps create <nombre-de-la-app>
```

```bash
fly secrets set --app <nombre-de-la-app> --stage \
  DATABASE_URL='postgresql+asyncpg://…?ssl=require' \
  S3_ENDPOINT_URL='https://<account-id>.r2.cloudflarestorage.com' \
  S3_ACCESS_KEY='…' S3_SECRET_KEY='…' \
  SITE_URL='https://<dominio>' \
  SMTP_HOST='…' SMTP_USERNAME='…' SMTP_PASSWORD='…'
```

```bash
fly tokens create deploy --app <nombre-de-la-app>
```

El último comando da el token para GitHub (`FLY_API_TOKEN`). La región, la máquina siempre encendida y el health check ya están en `fly.toml`.

## 5. Web (Netlify)

1. Crear un sitio vacío (**Add new site → Deploy manually**, sin conectar el repo: el deploy lo hace GitHub Actions). Anotar el **Site ID** (Site configuration → General).
2. En **Site configuration → Environment variables**, cargar:
   - `SITE_URL`: `https://<dominio>`
   - `API_INTERNAL_URL`: `https://<nombre-de-la-app>.fly.dev`
   - `MEDIA_INTERNAL_URL`: `https://fotos.<dominio>`
3. Crear un **Personal access token** (User settings → Applications) para GitHub (`NETLIFY_AUTH_TOKEN`).
4. En **Domain management**, agregar el dominio y seguir las instrucciones de DNS. Netlify emite el certificado HTTPS solo.

## 6. GitHub

En el repo, **Settings → Secrets and variables → Actions**:

| Tipo | Nombre | Valor |
|---|---|---|
| Secret | `FLY_API_TOKEN` | El token del paso 4 |
| Secret | `NETLIFY_AUTH_TOKEN` | El token del paso 5 |
| Secret | `BACKUP_DATABASE_URL` | La URL `postgresql://…?sslmode=require` del paso 1 |
| Variable | `FLY_APP` | `<nombre-de-la-app>` |
| Variable | `NETLIFY_SITE_ID` | El Site ID del paso 5 |
| Variable | `SITE_URL` | `https://<dominio>` |
| Variable | `API_INTERNAL_URL` | `https://<nombre-de-la-app>.fly.dev` |
| Variable | `MEDIA_INTERNAL_URL` | `https://fotos.<dominio>` |
| Variable | `DEPLOY_ENABLED` | `true` (al final, cuando todo lo demás está cargado) |

Después: **Actions → Deploy → Run workflow** sobre `main`. Ese primer deploy crea las tablas. El workflow termina pidiendo `https://<dominio>/api/health`: si responde 200, la web llega a la API, a la base y a las fotos.

## 7. Primer admin y contenido

La base de producción arranca vacía: el seed de `config/seed.toml` es solo para desarrollo. Hay que crear la cuenta del admin, que recibe un email para elegir su contraseña:

```bash
fly ssh console --app <nombre-de-la-app> -C "python -m app.cli create-admin dueño@ejemplo.com"
```

Desde el panel se cargan las categorías, los talles, los productos, las fotos de la home, los textos y los contactos.

## 8. Verificación final

- Abrir el sitio en el celular desde el link de la bio de Instagram, en iOS y en Android: navegar, abrir un producto y consultar por WhatsApp y por Instagram.
- Entrar al panel desde el celular, subir una foto con la cámara y publicar un producto.
- **IP de los visitantes (ADR 0006).** `fly.toml` pone `TRUSTED_PROXY_HOPS = "2"`: Netlify agrega la IP del visitante a `X-Forwarded-For` y el proxy de Fly suma la de Netlify. Para confirmarlo, mirar los headers que llegan a la API (`fly logs` con un log temporal, o un request con un `X-Forwarded-For` inventado). Con un valor de más, el límite de frecuencia se puede eludir; con uno de menos, todos los visitantes comparten el mismo cupo.

## Backups

`.github/workflows/backup.yml` corre los lunes a las 03:00 (hora de Argentina) y también se puede correr a mano. Guarda un `pg_dump` como artifact por 90 días (Actions → Backup → la corrida → Artifacts). Ese pedido semanal también evita que Neon suspenda la base del plan gratuito por falta de uso.

Para restaurar un backup en una base vacía:

```bash
pg_restore --no-owner --no-privileges --dbname 'postgresql://…?sslmode=require' catalog-AAAA-MM-DD.dump
```

Las fotos no tienen backup propio: R2 ya las guarda replicadas, y si se pierde una se vuelve a subir desde el panel.

## Problemas comunes

- **El deploy de la API falla en `release_command`**: falló una migración y sigue la versión anterior. El detalle está en el log del job o en `fly logs`.
- **La web carga pero no hay productos ni fotos**: revisar `API_INTERNAL_URL` y `MEDIA_INTERNAL_URL` en las variables de GitHub, que se usan al construir, y en las de Netlify, que se usan al servir. Después de cambiarlas, correr el deploy de nuevo.
- **No llegan los emails**: revisar los secrets `SMTP_*` y que el dominio del remitente esté verificado en el proveedor.
