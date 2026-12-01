# Copyright 2026 Akretion (http://www.akretion.com).
# @author Florian Mounier <florian.mounier@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from contextlib import contextmanager
from typing import Annotated
from unittest.mock import patch

from extendable_pydantic import StrictExtendableBaseModel

from odoo.addons.extendable_fastapi.tests.common import FastAPITransactionCase

from fastapi import APIRouter

test_hardening_router = APIRouter(tags=["test_hardening_router"])


class Out(StrictExtendableBaseModel):
    ignored: str | None = None
    message: str


class In(StrictExtendableBaseModel):
    message: str
    special: str | None = None
    value: Annotated[int, "Don’t validate"] | None = None
    ignored: Annotated[str, "Ignored by config"] | None = None
    submessage: "In | None" = None


@test_hardening_router.get("/get")
def get1() -> Out:
    return Out(message="get - 1")


@test_hardening_router.post("/post")
def post1(data: In) -> Out:
    message = ""
    ignored = ""
    iter_ = data
    while iter_:
        message += f" {iter_.message}"
        if iter_.ignored:
            ignored += f" {iter_.ignored}"
        iter_ = iter_.submessage
    return Out(message=f"Post1 {message}", ignored=ignored)


class TestFastapiHardening(FastAPITransactionCase):
    @contextmanager
    def _fields_config(self, config=None):
        with patch(
            "odoo.addons.fastapi_hardening.models.fastapi_hardening."
            "FastapiHardening.fields_config",
            return_value=config
            if config is not None
            else {
                "In.ignored": {"skip": True},
                "Out.ignored": {"skip": True},
                "In.special": {"-unicode_categories": {"Po"}},
            },
        ):
            yield

    def test_working_get(self):
        with (
            self._fields_config(),
            self._create_test_client(router=test_hardening_router) as test_client,
        ):
            response = test_client.get("/get")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["message"], "get - 1")

    def test_working_post_1(self):
        with (
            self._fields_config(),
            self._create_test_client(router=test_hardening_router) as test_client,
        ):
            response = test_client.post(
                "/post",
                json={
                    "message": "s-tring",
                    "value": 154,
                    "submessage": {
                        "message": "substring",
                        "ignored": "<>$([}(",
                        "submessage": {
                            "message": "subsubsttr@ing",
                            "special": "sensee-esens-",
                        },
                    },
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(
                response.json()["message"], "Post1  s-tring substring subsubsttr@ing"
            )
            self.assertEqual(response.json()["ignored"], " <>$([}(")

    def test_working_post_2_limit(self):
        with (
            self._fields_config(
                {
                    "In.message": {"max_length": 10000},
                    "Out.message": {"max_length": 10000},
                }
            ),
            self._create_test_client(router=test_hardening_router) as test_client,
        ):
            response = test_client.post(
                "/post",
                json={"message": "abc" * 400},
            )
            self.assertEqual(response.status_code, 200, response.text)

    def test_non_working_post_1(self):
        with (
            self._fields_config(),
            self._create_test_client(router=test_hardening_router) as test_client,
        ):
            response = test_client.post(
                "/post",
                json={
                    "message": "s-tring",
                    "value": 154,
                    "submessage": {
                        "message": "<>$([}(",
                        "submessage": {
                            "message": "subsubsttr@ing",
                            "special": "sensee-esens-",
                        },
                    },
                },
            )
            self.assertEqual(response.status_code, 422)
            self.assertEqual(
                response.json()["detail"][0]["msg"],
                "Value error, Field 'In.message' "
                "contains disallowed characters (<>$([}()",
            )

    def test_non_working_post_2_limit(self):
        with (
            self._fields_config(),
            self._create_test_client(router=test_hardening_router) as test_client,
        ):
            response = test_client.post(
                "/post",
                json={"message": "abc" * 400},
            )
            self.assertEqual(response.status_code, 422)
            self.assertEqual(
                response.json()["detail"][0]["msg"],
                "Value error, Field 'In.message' "
                "exceeds maximum length of 1000 characters "
                f"({'abc' * 42}ab...)",
            )

    def test_non_working_post_3_limit_out(self):
        with (
            self._fields_config(
                {
                    "In.message": {"max_length": 10000},
                }
            ),
            self._create_test_client(
                router=test_hardening_router, raise_server_exceptions=False
            ) as test_client,
        ):
            response = test_client.post(
                "/post",
                json={"message": "abc" * 400},
            )
            self.assertEqual(response.status_code, 500)

    def test_non_working_post_4_config(self):
        with (
            self._fields_config({}),
            self._create_test_client(router=test_hardening_router) as test_client,
        ):
            response = test_client.post(
                "/post",
                json={
                    "message": "s-tring",
                    "value": 154,
                    "submessage": {
                        "message": "substring",
                        "ignored": "<>$([}(",
                        "submessage": {
                            "message": "subsubsttr@ing",
                            "special": "sensee-esens-",
                        },
                    },
                },
            )
            self.assertEqual(response.status_code, 422)
            self.assertEqual(
                response.json()["detail"][0]["msg"],
                "Value error, Field 'In.ignored' contains disallowed characters "
                "(<>$([}()",
            )
