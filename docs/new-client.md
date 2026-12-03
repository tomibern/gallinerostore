# Crear un cliente nuevo

Cómo armar otra tienda con el mismo núcleo. El objetivo del discovery es tener una tienda nueva en menos de un día. Qué se puede cambiar sin tocar el núcleo: [customization.md](customization.md).

## 0. La primera vez: extraer el repo base (ADR 0001)

Mientras haya un solo cliente, el núcleo vive en este repo. Cuando llegue el segundo:

1. Crear un repo privado para el base (por ejemplo `catalogo-base`) a partir de una copia de este, y marcarlo como **template** en GitHub.
2. En el base, reemplazar lo del cliente por un ejemplo neutro:
   - `config/store.toml`: nombre y remitente de ejemplo, `brand = ""` (tema neutro).
   - `config/seed.toml`: talles, categorías y un par de productos genéricos, sin nombres de clubes.
   - `config/texts.json`: `{}`.
   - `brand/`: vacía.
   - Fotos del seed: genéricas.
3. Comprobar que no quedó nada del cliente: `grep -ri "river\|gallinero\|camiseta" apps/ packages/` no tiene que encontrar nada.
4. En `gallinerostore`, agregar el base como remoto: `git remote add upstream git@github.com:<cuenta>/catalogo-base.git`.

Desde ahí, los cambios del núcleo se hacen en el base y cada cliente los trae con un merge (ver «Actualizar un cliente»).

## 1. Crear el repo del cliente

En GitHub, **Use this template** sobre el repo base, privado. Clonarlo y agregar el base como remoto:

```bash
git remote add upstream git@github.com:<cuenta>/catalogo-base.git
```

## 2. `make setup`

Con Docker corriendo y [uv](https://docs.astral.sh/uv/) y Node 22 instalados:

```bash
make install
```

```bash
make setup
```

Pregunta el nombre de la tienda, la carpeta de la marca, el prefijo de los códigos, el email remitente, el WhatsApp, el Instagram y los dos colores de la marca. Con eso:

- crea `.env` desde `.env.example` si no existe;
- escribe `config/store.toml` y el contacto inicial en `config/seed.toml`;
- crea `brand/<marca>/` con `tokens.css` y la carpeta `public/` para el logo;
- corre las migraciones y el seed (`make seed`);
- crea el admin y le manda la invitación (en desarrollo, el email llega a Mailpit: <http://localhost:8025>).

Se puede repetir: cada pregunta propone el valor actual. Si la carpeta de la marca ya existe, no la toca.

## 3. Completar la marca y el contenido

1. Copiar el logo a `brand/<marca>/public/logo.svg` (o `.webp`/`.png`).
2. Ajustar colores y tipografías en `brand/<marca>/tokens.css`, si hace falta.
3. En `config/store.toml`: moneda, decimales, zona horaria, cómo se llama la colección (`collection_label`), funciones activas (`[features]`) y bloques de la home (`[home]`).
4. En `config/seed.toml`: talles, categorías, colecciones, versiones y etiquetas del rubro. Los productos del seed son de prueba: en producción se cargan desde el panel.
5. `make dev` y revisar la tienda en <http://localhost:3000> y el panel en <http://localhost:3000/admin>, en el celular y en la computadora.

Commitear `config/` y `brand/` en el repo del cliente.

## 4. Deploy

Seguir [deploy.md](deploy.md): cuentas, secrets de GitHub, primer deploy y admin de producción.

## Actualizar un cliente

Cada versión del base se publica con un tag (`v1.2.0`) y una entrada en `CHANGELOG.md` con sus notas de migración.

```bash
git fetch upstream --tags
```

```bash
git merge v1.2.0
```

Como el cliente solo toca `config/`, `brand/` y `custom/`, los conflictos son pocos. Antes de pushear, correr `make lint`, `make test` y `make e2e`: el deploy sale solo cuando la CI de `main` termina en verde, y las migraciones nuevas corren en ese deploy.
