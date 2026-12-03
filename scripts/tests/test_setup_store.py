"""Tests de ``scripts/setup_store.py`` (``make setup``): solo las funciones puras."""

import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import setup_store as setup  # noqa: E402

STORE = """# Comentario de arriba
[store]
name = "Vieja"
# Carpeta dentro de brand/
brand = "vieja"
code_prefix = "VI"

[email]
from_address = "a@vieja.com"
"""

SEED = """[settings]
on_order_notice = "Aviso"

[settings.contact_channels]
whatsapp = { number = "5491100000000" }
instagram = { username = "vieja" }

# Mensajes prearmados.
[settings.message_templates]
stock = "Hola"
"""


def test_slugify_saca_tildes_y_espacios() -> None:
    assert setup.slugify("Mi Tienda Ñandú") == "mi-tienda-nandu"
    assert setup.slugify("  ¡Zapas & Co.!  ") == "zapas-co"


def test_code_prefix_usa_las_iniciales() -> None:
    assert setup.code_prefix("Gallinero Store") == "GS"
    assert setup.code_prefix("La Tienda de Zapas Buenas") == "LTDZ"
    assert setup.code_prefix("Zapas") == "ZA"


@pytest.mark.parametrize(
    ("color", "text"),
    [("#ffffff", setup.DARK_TEXT), ("#e3262f", setup.WHITE), ("#1c1c1f", setup.WHITE)],
)
def test_text_on_elige_el_que_mas_contrasta(color: str, text: str) -> None:
    assert setup.text_on(color) == text


def test_darken_oscurece_cada_canal() -> None:
    assert setup.darken("#ff8000", 0.5) == "#804000"
    assert setup.darken("#000000") == "#000000"


def test_valid_color() -> None:
    assert setup.valid_color("#A1b2C3")
    assert not setup.valid_color("a1b2c3")
    assert not setup.valid_color("#abc")


def test_render_tokens_pisa_los_colores_de_marca() -> None:
    css = setup.render_tokens("Zapas", "#E3262F", "#ffffff")
    assert "--color-primary: #e3262f;" in css
    assert "--color-primary-contrast: #ffffff;" in css
    assert f"--color-on-accent: {setup.DARK_TEXT};" in css


def test_set_toml_value_cambia_solo_esa_clave_y_conserva_comentarios() -> None:
    text = setup.set_toml_value(STORE, "store", "name", 'La "Nueva"')
    data = tomllib.loads(text)
    assert data["store"]["name"] == 'La "Nueva"'
    assert data["store"]["brand"] == "vieja"
    assert "# Carpeta dentro de brand/" in text
    assert "# Comentario de arriba" in text


def test_set_toml_value_no_confunde_secciones() -> None:
    text = setup.set_toml_value(STORE, "email", "from_address", "hola@nueva.com")
    data = tomllib.loads(text)
    assert data["email"]["from_address"] == "hola@nueva.com"
    assert data["store"]["code_prefix"] == "VI"


def test_set_toml_value_agrega_una_clave_que_falta() -> None:
    text = setup.set_toml_value(STORE, "email", "from_name", "Nueva")
    assert tomllib.loads(text)["email"] == {"from_address": "a@vieja.com", "from_name": "Nueva"}


def test_set_toml_value_sin_la_seccion_avisa() -> None:
    with pytest.raises(KeyError):
        setup.set_toml_value(STORE, "features", "metrics", "true")


def test_get_toml_value() -> None:
    assert setup.get_toml_value(STORE, "store", "name") == "Vieja"
    assert setup.get_toml_value(STORE, "store", "nope") is None
    assert setup.get_toml_value(STORE, "nope", "name") is None


def test_set_contact_reemplaza_los_canales_y_deja_el_resto() -> None:
    text = setup.set_contact(SEED, "5492210000000", "nueva")
    data = tomllib.loads(text)
    assert data["settings"]["contact_channels"] == {
        "whatsapp": {"number": "5492210000000"},
        "instagram": {"username": "nueva"},
    }
    assert data["settings"]["message_templates"] == {"stock": "Hola"}
    assert "# Mensajes prearmados." in text


def test_set_contact_sin_un_canal_lo_saca() -> None:
    data = tomllib.loads(setup.set_contact(SEED, "", "nueva"))
    assert data["settings"]["contact_channels"] == {"instagram": {"username": "nueva"}}


def test_limpia_whatsapp_e_instagram() -> None:
    assert setup.clean_whatsapp("+54 9 (221) 000-0000") == "5492210000000"
    assert setup.clean_instagram(" @tienda ") == "tienda"


def test_los_archivos_reales_se_pueden_actualizar() -> None:
    """El store.toml y el seed.toml del repo tienen las secciones que toca el setup."""
    root = Path(__file__).resolve().parents[2]
    store = (root / "config" / "store.toml").read_text(encoding="utf-8")
    seed = (root / "config" / "seed.toml").read_text(encoding="utf-8")
    store = setup.set_toml_value(store, "store", "name", "Otra")
    store = setup.set_toml_value(store, "email", "from_name", "Otra")
    assert tomllib.loads(store)["store"]["name"] == "Otra"
    data = tomllib.loads(setup.set_contact(seed, "123", "otra"))
    assert data["settings"]["contact_channels"]["instagram"] == {"username": "otra"}
    assert data["settings"]["message_templates"]


def test_main_arma_la_tienda_en_un_fork(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "store.toml").write_text(STORE, encoding="utf-8")
    (tmp_path / "config" / "seed.toml").write_text(SEED, encoding="utf-8")
    (tmp_path / ".env.example").write_text("DATABASE_URL=x\n", encoding="utf-8")
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    monkeypatch.setattr(setup, "STORE_TOML", tmp_path / "config" / "store.toml")
    monkeypatch.setattr(setup, "SEED_TOML", tmp_path / "config" / "seed.toml")
    answers = iter(
        [
            "Zapas del Sur",  # nombre
            "",  # marca: la propuesta (zapas-del-sur)
            "",  # prefijo: el propuesto (ZDS)
            "hola@zapas.com",
            "+54 9 221 000-0000",
            "@zapasdelsur",
            "#zzzzzz",  # color inválido: vuelve a preguntar
            "#ff6600",
            "",  # acento: el propuesto
            "dueno@zapas.com",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    commands: list[tuple[str, ...]] = []
    monkeypatch.setattr(setup, "run", lambda *command: commands.append(command))

    assert setup.main() == 0

    store = tomllib.loads((tmp_path / "config" / "store.toml").read_text(encoding="utf-8"))
    assert store["store"] == {
        "name": "Zapas del Sur",
        "brand": "zapas-del-sur",
        "code_prefix": "ZDS",
    }
    assert store["email"] == {"from_address": "hola@zapas.com", "from_name": "Zapas del Sur"}
    seed = tomllib.loads((tmp_path / "config" / "seed.toml").read_text(encoding="utf-8"))
    assert seed["settings"]["contact_channels"] == {
        "whatsapp": {"number": "5492210000000"},
        "instagram": {"username": "zapasdelsur"},
    }
    tokens = (tmp_path / "brand" / "zapas-del-sur" / "tokens.css").read_text(encoding="utf-8")
    assert "--color-primary: #ff6600;" in tokens
    assert (tmp_path / "brand" / "zapas-del-sur" / "public").is_dir()
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "DATABASE_URL=x\n"
    assert commands == [("make", "seed"), ("make", "admin", "EMAIL=dueno@zapas.com")]
