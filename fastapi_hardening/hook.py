# Copyright 2026 Akretion (http://www.akretion.com).
# @author Florian Mounier <florian.mounier@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from typing import cast

from extendable_pydantic import ExtendableModelMeta
from typing_extensions import Self

from odoo.addons.fastapi.context import odoo_env_ctx

from extendable import context
from extendable.registry import ExtendableClassesRegistry, ExtendableRegistryListener
from pydantic import BaseModel, ValidationInfo, model_validator
from pydantic._internal._decorators import Decorator


class RegistryListener(ExtendableRegistryListener):
    def on_registry_initialized(self, registry: ExtendableClassesRegistry) -> None:
        def check_model(self, info: ValidationInfo) -> Self:
            env = odoo_env_ctx.get()
            env["fastapi.hardening"]._check_model(self, info)
            return self

        models = [
            cast(type[BaseModel], cls)
            for cls in registry._extendable_classes.values()
            if issubclass(type(cls), ExtendableModelMeta)
        ]
        token = context.extendable_registry.set(registry)
        try:
            for model in models:
                check_str_validator = model_validator(mode="after")(check_model)
                model.check_model = check_str_validator
                model.__pydantic_decorators__.model_validators["check_model"] = (
                    Decorator.build(
                        model,
                        cls_var_name="check_model",
                        shim=None,
                        info=check_str_validator.decorator_info,
                    )
                )

                model.model_rebuild(force=True)
        finally:
            context.extendable_registry.reset(token)


ExtendableClassesRegistry.listeners.append(RegistryListener())
