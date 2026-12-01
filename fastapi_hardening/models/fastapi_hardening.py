# Copyright 2026 Akretion (http://www.akretion.com).
# @author Florian Mounier <florian.mounier@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).


import unicodedata
from types import UnionType
from typing import Annotated, Any, Union, get_args, get_origin

from odoo import api, models

from pydantic import BaseModel, ValidationInfo


def is_str_annotation(tp: Any) -> bool:
    if hasattr(tp, "__supertype__"):
        return is_str_annotation(tp.__supertype__)

    origin = get_origin(tp)
    if origin is None:
        return isinstance(tp, type) and issubclass(tp, str)

    if origin is Annotated:
        return is_str_annotation(get_args(tp)[0])

    if origin is Union or origin is UnionType:
        non_none_args = [arg for arg in get_args(tp) if arg is not type(None)]
        return bool(non_none_args) and any(
            is_str_annotation(arg) for arg in non_none_args
        )

    return False


class FastapiHardening(models.AbstractModel):
    _name = "fastapi.hardening"
    _description = "Fastapi hardening"

    @api.model
    def config(self) -> dict:
        return {
            "skip": False,
            "unicode_categories": {
                "Lu",  # Uppercase_Letter: an uppercase letter
                "Ll",  # Lowercase_Letter: a lowercase letter
                # "Lt",  # Titlecase_Letter: a digraph encoded as a single
                #          character, with first part uppercase
                # "Lm",  # Modifier_Letter: a modifier letter
                # "Lo",  # Other_Letter: other letters,
                #        including syllables and ideographs
                # "Mn",  # Nonspacing_Mark: a nonspacing combining mark
                #          (zero advance width)
                # "Mc",  # Spacing_Mark: a spacing combining mark
                #          (positive advance width)
                # "Me",  # Enclosing_Mark: an enclosing combining mark
                "Nd",  # Decimal_Number: a decimal digit
                # "Nl",  # Letter_Number: a letterlike numeric character
                # "No",  # Other_Number: a numeric character of other type
                # "Pc",  # Connector_Punctuation: a connecting punctuation mark,
                #          like a tie
                "Pd",  # Dash_Punctuation: a dash or hyphen punctuation mark
                "Ps",  # Open_Punctuation: an opening punctuation mark (of a pair)
                "Pe",  # Close_Punctuation: a closing punctuation mark (of a pair)
                # "Pi",  # Initial_Punctuation: an initial quotation mark
                # "Pf",  # Final_Punctuation: a final quotation mark
                "Po",  # Other_Punctuation: a punctuation mark of other type
                # "Sm",  # Math_Symbol: a symbol of mathematical use
                "Sc",  # Currency_Symbol: a currency sign
                # "Sk",  # Modifier_Symbol: a non-letterlike modifier symbol
                # "So",  # Other_Symbol: a symbol of other type
                "Zs",  # Space_Separator: a space character (of various non-zero widths)
                # "Zl",  # Line_Separator: U+2028 LINE SEPARATOR only
                # "Zp",  # Paragraph_Separator: U+2029 PARAGRAPH SEPARATOR only
                # "Cc",  # Control: a C0 or C1 control code
                # "Cf",  # Format: a format control character
                # "Cs",  # Surrogate: a surrogate code point
                # "Co",  # Private_Use: a private-use character
                # "Cn",  # Unassigned: a reserved unassigned code point or
                #          a noncharacter
            },
            "whitelist_characters": {"²", "³"},
            "blacklist_characters": {},
            "max_length": 1000,
        }

    @api.model
    def fields_config(self) -> dict:
        return {}

    @api.model
    def _field_config(self, field_name) -> dict:
        config = self.config()
        fields_config = self.fields_config()
        if field_name in fields_config:
            for key, value in fields_config[field_name].items():
                mod = None
                if key and key[0] in {"+", "-"}:
                    mod, key = key[0], key[1:]

                if key not in config:
                    continue
                if isinstance(config[key], set):
                    if not isinstance(value, set):
                        value = {value}
                    if mod == "+":
                        config[key] |= value
                    elif mod == "-":
                        config[key] -= value
                    else:
                        config[key] = value
                else:
                    config[key] = value

        config["field"] = field_name
        return config

    @api.model
    def _check_character(self, char: str, config: dict) -> bool:
        return (
            char in config["whitelist_characters"]
            or unicodedata.category(char) in config["unicode_categories"]
        ) and char not in config["blacklist_characters"]

    @api.model
    def _check_characters(self, val: str, config: dict) -> bool:
        return not any(not self._check_character(char, config) for char in val)

    @api.model
    def _check_model(self, model: BaseModel, info: ValidationInfo) -> type:
        # Check all str fields:
        Model = type(model)
        for field_name, field_info in Model.model_fields.items():
            if is_str_annotation(field_info.annotation):
                fqn = f"{Model.__name__}.{field_name}"
                if not isinstance(getattr(model, field_name, None), str):
                    continue
                config = self._field_config(fqn)
                if config["skip"]:
                    continue

                value = getattr(model, field_name)
                if config["max_length"] and len(value) > config["max_length"]:
                    if len(value) > 128:
                        value = value[:128] + "..."
                    raise ValueError(
                        f"Field '{fqn}' exceeds maximum length of "
                        f"{config['max_length']} characters ({value})"
                    )
                if not self._check_characters(value, config):
                    raise ValueError(
                        f"Field '{fqn}' contains disallowed characters ({value})"
                    )

        return self
