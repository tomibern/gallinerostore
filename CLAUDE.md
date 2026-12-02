# Gallinero Store

Catálogo web responsive (tienda pública + panel admin) donde cada consulta termina en WhatsApp o Instagram. Sin carrito ni pagos. Es el primer cliente de un sistema de catálogo reutilizable que se forkea por cliente.

- Discovery y MVP completo: `docs/discovery.md` (fuente de verdad del alcance, modelo de datos y decisiones técnicas).
- Vocabulario del dominio: `GLOSSARY.md`. Usá esos términos en código, issues y tests.
- Decisiones de arquitectura: `docs/adr/` (se crean a medida que se toman).

## Arquitectura

Monorepo:

- `apps/api`: FastAPI (Python 3.12+, uv, SQLAlchemy 2 async, Alembic, Pydantic v2). Toda la lógica de negocio vive acá.
- `apps/web`: Next.js (App Router, TypeScript, Tailwind, shadcn/ui en el admin). Solo muestra datos y llama a la API; no accede a la base.
- `packages/api-client`: cliente TypeScript generado desde el OpenAPI de la API. No se edita a mano.
- Local: `docker compose` con Postgres y almacenamiento compatible con S3; `make dev` levanta todo.

## Reglas que no se negocian

- **Núcleo genérico.** En `apps/` no aparece nada de River, camisetas ni Gallinero. Lo específico va en `config/store.toml`, `brand/`, `custom/` o en la base de datos.
- **Capas en la API.** Cada módulo de dominio (`catalog`, `media`, `auth`, `events`, `metrics`, `settings`) tiene router → service → repository. Los routers no tienen lógica.
- **Migraciones.** Nunca se edita una migración de Alembic ya commiteada; siempre se crea una nueva.
- **Textos fuera de los componentes.** Los textos de UI salen del diccionario (es-AR por defecto).
- **Todo comportamiento nuevo llega con tests**, escritos al terminar el ticket: pytest + httpx en la API, Vitest + Playwright en la web. `/tdd` para bugs y reglas delicadas.
- **Sin atribución de Claude** en commits ni PRs: nada de `Co-Authored-By: Claude` ni "Generated with Claude Code". El hook `commit-msg` de pre-commit (`scripts/strip-claude-attribution.sh`) lo quita si se cuela.

## Idioma

Documentación, issues, textos de UI, comentarios y docstrings en español rioplatense. Identificadores (variables, funciones, tablas, endpoints) y mensajes de commit en inglés con Conventional Commits (`feat:`, `fix:`, `chore:`).

## Commits y PRs

- Un commit por funcionalidad o corrección: infraestructura, cada feature de la API, cada feature de la web, docs y cada fix van separados. El lockfile va en el mismo commit que el cambio de dependencias que lo generó.
- Una rama y una PR por ticket (`feat/<n>-<slug>`), con `Closes #<n>` en la descripción. Nunca un push gigante de un solo commit.

## Cómo trabaja el agente

El agente tiene autonomía para avanzar: toma el siguiente ticket `ready-for-agent` sin bloqueos, lo construye y abre la PR, sin pedir permiso entre pasos. Nada de `/research`, `/grill-with-docs` ni `/implement`: si una duda de alcance no la resuelven el ticket ni `docs/discovery.md`, decide lo más simple que cumpla el ticket, lo anota en la PR y sigue. Solo frena para lo que sea del dueño (credenciales, deploy, decisiones de negocio sin pista en los docs). Detalle en `docs/agents/skills.md`.

Por ticket: rama `feat/<n>-<slug>` desde `main` → construir → tests → `make lint` y `make test` (y `make e2e` si toca la web) → commits por funcionalidad → PR con `Closes #N` → con todo en verde, el agente la mergea.

### Issue tracker

Los issues viven en GitHub Issues de `tomibern/gallinerostore` y se manejan con `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

Las cinco etiquetas por defecto (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: un `GLOSSARY.md` y `docs/adr/` en la raíz. See `docs/agents/domain.md`.
