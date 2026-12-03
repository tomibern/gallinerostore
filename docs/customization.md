# Personalizar una tienda

Qué puede cambiar cada cliente sin tocar el núcleo (`apps/` y `packages/`). Si algo de esta lista no alcanza, el cambio va en el núcleo y sirve para todos los clientes: un cliente nunca edita `apps/`, porque después no podría traer las versiones nuevas del base.

## Dónde va cada cosa

| Qué | Dónde | Cuándo se aplica |
|---|---|---|
| Nombre, moneda, decimales, prefijo de código, zona horaria | `config/store.toml` → `[store]` | Al reiniciar la API y la web |
| Remitente de los emails | `config/store.toml` → `[email]` | Al reiniciar la API |
| Funciones activas | `config/store.toml` → `[features]` | Al reiniciar |
| Carruseles de la home | `config/store.toml` → `[home]` + fotos desde el panel | Al reiniciar |
| Colores, tipografías y logo | `brand/<marca>/` | En el próximo build de la web |
| Textos de la tienda, el panel y los emails | `config/texts.json` | En el próximo build (web) o al reiniciar (API) |
| Talles, categorías, colecciones, versiones, etiquetas | `config/seed.toml` → `make seed` | Al correr el seed |
| Productos, fotos, contacto, mensajes prearmados, «Cómo comprar», preguntas frecuentes, aviso de encargue | Panel admin | En el momento |

## Funciones (`[features]`)

| Clave | Qué apaga |
|---|---|
| `collections` | La colección (equipo, marca) en el producto, los filtros y el panel |
| `versions` | Las versiones (retro, jugador…) |
| `on_order` | El encargue: la sección «A pedido», el modo de venta por encargue en el panel y el paso de un producto agotado a encargue |
| `instagram` | El botón y el canal de Instagram |
| `metrics` | El registro de visitas y consultas, y el panel de métricas |
| `product_story` | La historia del producto (hitos, cifras y dato curioso) |

`collection_label` en `[store]` define cómo se llama la colección en la tienda y en el panel (por ejemplo «Equipo» o «Marca»).

## Marca (`brand/<marca>/`)

`config/store.toml` elige la carpeta con `brand = "<marca>"`. Sin marca se usa el tema neutro del núcleo.

- `tokens.css` pisa las variables de `apps/web/app/globals.css`:
  - colores: `--color-primary`, `--color-primary-strong`, `--color-primary-contrast`, `--color-accent`, `--color-on-accent`, `--color-on-accent-muted`, `--color-bg`, `--color-surface`, `--color-text`, `--color-muted`, `--color-border`, `--color-ok`, `--color-error`;
  - tipografías: `--font-display`, `--font-body`. Las fuentes propias van con `@font-face` apuntando a `/brand/fonts/...`.
- `public/` se sirve en `/brand/`. El logo es el primero que exista de `logo.svg`, `logo.webp` y `logo.png`.

Revisar el contraste: el texto sobre `--color-primary` usa `--color-primary-contrast`, y sobre `--color-accent` usa `--color-on-accent`. `make setup` elige blanco o casi negro según cuál se lea mejor.

`scripts/sync-brand.mjs` copia todo esto a la web antes de `next dev`, de `next build` y del typecheck. Lo que genera está en `.gitignore`.

## Textos (`config/texts.json`)

Un objeto plano `clave → texto` que pisa el diccionario del núcleo (`apps/web/lib/texts/es-AR.ts` en la web y los textos de la API, por ejemplo los de los emails). Cada lado toma solo las claves que conoce; una clave que no existe se ignora. Las variables entre llaves (`{name}`) tienen que quedar.

```json
{
  "store.tagline": "Zapatillas importadas · envíos a todo el país",
  "home.blocks.lanzamientos.title": "Lanzamientos"
}
```

Los textos de cada carrusel de la home van en `home.blocks.<clave>.title` y `home.blocks.<clave>.text`, con la misma clave que en `[home] blocks`.

## Contenido inicial (`config/seed.toml`)

`make seed` se puede repetir sin duplicar. Carga talles por grupo, categorías (con subcategorías), colecciones, versiones, etiquetas, productos de prueba con fotos, los ajustes iniciales (contacto, mensajes prearmados, «Cómo comprar», preguntas frecuentes) y las fotos de la home. En producción, la base arranca vacía y todo eso se carga desde el panel. Los precios van en la unidad menor de la moneda (ADR 0002).

## `custom/`

Reservada para componentes propios de un cliente (secciones especiales de la home). Hoy no hay puntos de extensión. El primer cliente que lo necesite define uno en el núcleo, con un componente neutro por defecto, y lo documenta acá.
