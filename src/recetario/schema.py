"""What the model must return for a video, and the single outcome that gets stored for it."""

from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Unit(StrEnum):
    G = "g"
    KG = "kg"
    ML = "ml"
    L = "l"
    OZ = "oz"
    LB = "lb"
    TAZA = "taza"
    CUCHARADA = "cucharada"
    CUCHARADITA = "cucharadita"
    UNIDAD = "unidad"
    DIENTE = "diente"
    REBANADA = "rebanada"
    HOJA = "hoja"
    RAMA = "rama"
    PUNADO = "puñado"
    PIZCA = "pizca"
    CM = "cm"
    PAQUETE = "paquete"
    LATA = "lata"
    ATADO = "atado"


class Source(StrEnum):
    CAPTION = "caption"
    SPEECH = "speech"
    SCREEN_TEXT = "screen_text"
    SEEN = "seen"


class Ingredient(Strict):
    name: str = Field(
        min_length=1, description="Nombre genérico en español de Chile, singular, sin cantidad ni preparación"
    )
    original_text: str = Field(
        description="Palabras exactas de la fuente, en su idioma. Vacío si solo se ve en la imagen"
    )
    quantity: float | None = Field(gt=0, description="null si la fuente no dice un número")
    quantity_max: float | None = Field(
        gt=0, description="Límite superior si la fuente da un rango, si no null"
    )
    unit: Unit | None = Field(description="null si la fuente no dice unidad")
    preparation: str | None = Field(description="Por ejemplo 'picado fino'. null si no se dice")
    optional: bool
    main: bool = Field(description="true si sin este ingrediente el plato sería otro")
    source: Source = Field(description="De dónde sale el ingrediente y su cantidad")

    @model_validator(mode="after")
    def quantities_need_a_stated_source(self) -> Self:
        if self.quantity is None:
            if self.quantity_max is not None:
                raise ValueError(f"{self.name}: range without a quantity")
            return self
        if self.source is Source.SEEN or not self.original_text:
            raise ValueError(f"{self.name}: quantity {self.quantity} has no stated source")
        if self.quantity_max is not None and self.quantity_max < self.quantity:
            raise ValueError(f"{self.name}: range is reversed")
        return self


class Recipe(Strict):
    title: str = Field(min_length=1, description="Título propio y descriptivo en español")
    dish: str = Field(min_length=1, description="Nombre común del plato en español, sin adjetivos ni marca")
    kind: Literal["plato", "salsa", "sopa", "acompañamiento", "postre", "bebida", "base", "pan"]
    summary: str = Field(description="Una frase propia que describe el plato")
    servings: int | None = Field(gt=0, description="null si la fuente no lo dice")
    minutes: int | None = Field(gt=0, description="null si la fuente no lo dice")
    ingredients: list[Ingredient] = Field(min_length=1)
    steps: list[str] = Field(
        description="Pasos en español, con palabras propias, sin inventar tiempos ni temperaturas"
    )
    incomplete: bool = Field(description="true si el video remite a otro sitio para la receta completa")


class Extraction(Strict):
    """The response of the model for one video, with zero, one or several recipes."""

    language: Literal["es", "en", "ja", "th", "zh", "otro", "sin_palabras"]
    outcome: Literal["recipes", "no_recipe"]
    no_recipe_reason: str | None = Field(description="Por qué no hay receta. null si hay recetas")
    recipes: list[Recipe]

    @model_validator(mode="after")
    def outcome_matches_recipes(self) -> Self:
        if (self.outcome == "recipes") != bool(self.recipes):
            raise ValueError(f"outcome {self.outcome} with {len(self.recipes)} recipes")
        if self.outcome == "no_recipe" and not self.no_recipe_reason:
            raise ValueError("no_recipe without a reason")
        return self


class VideoRecord(Strict):
    """The one stored outcome of a video."""

    video_id: str
    model: str
    prompt_version: int
    outcome: Literal["recipes", "no_recipe", "failed"]
    failure: str | None = None
    extraction: Extraction | None = None

    @model_validator(mode="after")
    def outcome_is_explained(self) -> Self:
        if self.outcome == "failed":
            if not self.failure or self.extraction:
                raise ValueError("a failed video needs a reason and no extraction")
        elif self.extraction is None or self.failure or self.extraction.outcome != self.outcome:
            raise ValueError("the outcome does not match the extraction")
        return self
