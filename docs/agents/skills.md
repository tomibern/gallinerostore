# Flujo de trabajo del agente

Las skills que quedan en `.claude/skills/` vienen de [mattpocock/skills](https://github.com/mattpocock/skills) (MIT). Se sacaron `research`, `grill-*`, `grilling`, `implement` e `implement-spec`: sumaban pasos y daban lugar a que el agente inventara respuestas en vez de leer el código y los docs.

## Construir un ticket

1. Elegir el siguiente issue `ready-for-agent` sin bloqueos abiertos (`gh issue list --label ready-for-agent`). El ticket, la spec de su épica y `docs/discovery.md` son la fuente de verdad; el código existente manda sobre cualquier suposición.
2. Rama `feat/<n>-<slug>` desde `main` actualizado.
3. Construir el ticket completo y escribir sus tests al final (pytest + httpx en la API, Vitest + Playwright en la web). `/tdd` solo para bugs o reglas delicadas.
4. `make lint`, `make test` y `make e2e` si toca la web. No se abre PR con algo en rojo.
5. Commits por funcionalidad (Conventional Commits, en inglés) y PR con `/pr` y `Closes #N`. Si hubo que decidir algo que el ticket no decía, va en una sección «Decisiones» de la PR.
6. Cuando lint y tests pasan (local y CI), el agente mergea la PR él mismo (`gh pr merge --merge --delete-branch`) y sigue con el próximo ticket sin esperar confirmación.

## Cuándo frenar y preguntar

- Hace falta algo que solo tiene el dueño: credenciales, cuentas, deploy, contenido real (fotos, textos de la marca).
- Una decisión de negocio que no aparece en el ticket, la spec ni el discovery y que sería cara de revertir.
- Algo que contradice las reglas de `CLAUDE.md`.

Todo lo demás lo resuelve el agente con la opción más simple que cumpla el ticket.

## Skills que siguen disponibles

- `/code-review`: revisión opcional antes de la PR, para cambios grandes.
- `/pr`: cuerpo de la PR.
- `/tdd` y `/diagnosing-bugs`: bugs y reglas delicadas.
- `/to-spec` y `/to-tickets`: solo si aparece una funcionalidad nueva fuera del discovery.
