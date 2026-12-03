"""Arma una tienda nueva en un fork del repo base: ``make setup``.

Pregunta el nombre, la marca, los colores, el contacto y el remitente de los emails, y:

1. crea ``.env`` desde ``.env.example`` si no existe;
2. escribe esos datos en ``config/store.toml`` y el contacto en ``config/seed.toml``;
3. crea ``brand/<marca>/`` con los colores (si no existe);
4. corre las migraciones y el seed (``make seed``);
5. crea la cuenta del admin y le manda la invitación (``make admin``).

Solo usa la biblioteca estándar. Se puede repetir: cada pregunta propone el valor actual.
Guía completa: ``docs/new-client.md``.
"""

import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE_TOML = ROOT / "config" / "store.toml"
SEED_TOML = ROOT / "config" / "seed.toml"

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
DARK_TEXT = "#1c1c1f"
WHITE = "#ffffff"


def slugify(text: str) -> str:
    """«Mi Tienda Ñandú» → ``mi-tienda-nandu``."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def code_prefix(name: str) -> str:
    """Prefijo del código de producto: las iniciales del nombre (de 2 a 4 letras)."""
    words = slugify(name).split("-")
    initials = "".join(word[0] for word in words if word).upper()
    if len(initials) >= 2:
        return initials[:4]
    return (slugify(name).replace("-", "")[:2] or "PR").upper()


def valid_color(value: str) -> bool:
    return HEX.match(value) is not None


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _luminance(color: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def text_on(color: str) -> str:
    """El texto que se lee mejor sobre ``color``: blanco o casi negro."""
    return WHITE if contrast_ratio(color, WHITE) >= contrast_ratio(color, DARK_TEXT) else DARK_TEXT


def darken(color: str, amount: float = 0.2) -> str:
    return "#" + "".join(f"{round(c * (1 - amount)):02x}" for c in _rgb(color))


def render_tokens(store_name: str, primary: str, accent: str) -> str:
    """``tokens.css`` de una marca nueva: pisa los colores de marca del tema neutro."""
    return f"""/* Marca {store_name}: pisa los tokens neutros del núcleo (apps/web/app/globals.css).
   Generado por `make setup`; se puede editar a mano. Las rutas /brand/* salen de
   public/ (scripts/sync-brand.mjs). */

:root {{
  --color-primary: {primary.lower()};
  --color-primary-strong: {darken(primary).lower()};
  --color-primary-contrast: {text_on(primary)};
  --color-accent: {accent.lower()};
  --color-on-accent: {text_on(accent)};
}}
"""


def render_brand_readme(store_name: str) -> str:
    return f"""# Marca {store_name}

- `tokens.css`: colores (y tipografías, si hacen falta) que pisan el tema neutro del núcleo.
- `public/`: se sirve en `/brand/` (lo copia `scripts/sync-brand.mjs`). El logo va acá como
  `logo.svg`, `logo.webp` o `logo.png`.
"""


def _toml_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def set_toml_value(text: str, section: str, key: str, value: str) -> str:
    """Cambia ``key = "…"`` dentro de ``[section]`` sin tocar comentarios ni el resto.

    Si la clave no está en la sección, la agrega al final de la sección.
    """
    header = re.compile(rf"^\[{re.escape(section)}\]\s*$", re.M)
    match = header.search(text)
    if match is None:
        raise KeyError(f"Falta la sección [{section}]")
    start = match.end()
    following = re.compile(r"^\[", re.M).search(text, start)
    end = following.start() if following else len(text)
    body = text[start:end]
    line = re.compile(rf"^{re.escape(key)}\s*=.*$", re.M)
    new_line = f"{key} = {_toml_string(value)}"
    if line.search(body):
        body = line.sub(lambda _: new_line, body, count=1)
    else:
        body = body.rstrip("\n") + f"\n{new_line}\n\n"
    return text[:start] + body + text[end:]


def get_toml_value(text: str, section: str, key: str) -> str | None:
    header = re.compile(rf"^\[{re.escape(section)}\]\s*$", re.M)
    match = header.search(text)
    if match is None:
        return None
    following = re.compile(r"^\[", re.M).search(text, match.end())
    body = text[match.end() : following.start() if following else len(text)]
    found = re.search(rf'^{re.escape(key)}\s*=\s*"((?:[^"\\]|\\.)*)"', body, re.M)
    return found.group(1) if found else None


def set_contact(seed: str, whatsapp: str, instagram: str) -> str:
    """El contacto inicial del seed (el admin lo cambia después desde el panel)."""
    lines: list[str] = []
    if whatsapp:
        lines.append(f"whatsapp = {{ number = {_toml_string(whatsapp)} }}")
    if instagram:
        lines.append(f"instagram = {{ username = {_toml_string(instagram)} }}")
    header = re.compile(r"^\[settings\.contact_channels\]\s*$", re.M)
    match = header.search(seed)
    if match is None:
        raise KeyError("Falta la sección [settings.contact_channels] en el seed")
    following = re.compile(r"^(\[|#)", re.M).search(seed, match.end())
    end = following.start() if following else len(seed)
    body = "\n" + "\n".join(lines) + "\n\n"
    return seed[: match.end()] + body + seed[end:]


def clean_whatsapp(value: str) -> str:
    return re.sub(r"[\s+().-]", "", value)


def clean_instagram(value: str) -> str:
    return value.strip().removeprefix("@")


# --- Interacción -------------------------------------------------------------------


def ask(question: str, default: str = "", check: "re.Pattern[str] | None" = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        answer = input(f"{question}{suffix}: ").strip() or default
        if check is None or check.match(answer):
            return answer
        print("  Valor inválido, probá de nuevo.")


def run(*command: str) -> None:
    print(f"\n$ {' '.join(command)}")
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> int:
    print("Tienda nueva. Enter deja el valor entre corchetes.\n")
    env = ROOT / ".env"
    if not env.exists():
        shutil.copy(ROOT / ".env.example", env)
        print("Creé .env desde .env.example (valores de desarrollo).\n")

    store = STORE_TOML.read_text(encoding="utf-8")
    seed = SEED_TOML.read_text(encoding="utf-8")

    name = ask("Nombre de la tienda", get_toml_value(store, "store", "name") or "")
    brand = ask(
        "Carpeta de la marca en brand/",
        slugify(name),
        re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$"),
    )
    prefix = ask(
        "Prefijo de los códigos de producto",
        code_prefix(name),
        re.compile(r"^[A-Z]{1,6}$"),
    )
    sender = ask(
        "Email remitente (recuperar la contraseña)",
        get_toml_value(store, "email", "from_address") or "",
        re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    )
    whatsapp = clean_whatsapp(ask("WhatsApp, con código de país (vacío: sin WhatsApp)"))
    instagram = clean_instagram(ask("Usuario de Instagram (vacío: sin Instagram)"))

    for key, value in (("name", name), ("brand", brand), ("code_prefix", prefix)):
        store = set_toml_value(store, "store", key, value)
    store = set_toml_value(store, "email", "from_address", sender)
    store = set_toml_value(store, "email", "from_name", name)
    STORE_TOML.write_text(store, encoding="utf-8")
    SEED_TOML.write_text(set_contact(seed, whatsapp, instagram), encoding="utf-8")
    print("\nGuardé config/store.toml y el contacto de config/seed.toml.")

    brand_dir = ROOT / "brand" / brand
    if brand_dir.exists():
        print(f"brand/{brand}/ ya existe: no la toco.")
    else:
        color = re.compile(HEX.pattern)
        primary = ask("Color principal (botones), en hex", "#2f5bd3", color)
        accent = ask("Color de acento (encabezados), en hex", "#1c1c1f", color)
        (brand_dir / "public").mkdir(parents=True)
        (brand_dir / "tokens.css").write_text(
            render_tokens(name, primary, accent), encoding="utf-8"
        )
        (brand_dir / "README.md").write_text(render_brand_readme(name), encoding="utf-8")
        print(f"Creé brand/{brand}/. El logo va en brand/{brand}/public/logo.svg (o .webp/.png).")

    run("make", "seed")
    admin = ask("\nEmail del admin (vacío: después, con make admin)")
    if admin:
        run("make", "admin", f"EMAIL={admin}")

    print("\nListo. `make dev` levanta la tienda en http://localhost:3000.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
        sys.exit(130)
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
