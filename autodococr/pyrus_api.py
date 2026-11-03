"""Pyrus endpoints are inert until called; offline preview never creates a client."""
import os
from typing import Literal
from fastapi import APIRouter
from pydantic import Field, model_validator
from .contracts import PipelineError
from .masks import StrictModel, DOCUMENT_MODELS
from .pyrus_client import PyrusClient, PyrusConfig
from .pyrus_mapping import load_mapping, plan_updates
from .pyrus_service import PyrusService


class ProcessRequest(StrictModel):
    mode: Literal['preview', 'apply'] = 'preview'


class RecognizedDocument(StrictModel):
    document_type: Literal['pts', 'epts', 'sts', 'psm', 'passport']
    fields: dict[str, str | int | float | None]

    @model_validator(mode='after')
    def known_document_fields(self):
        DOCUMENT_MODELS[self.document_type].model_validate(self.fields)
        return self


class OfflinePreview(StrictModel):
    task: dict
    form: dict
    documents: list[RecognizedDocument] = Field(max_length=100)


def pyrus_router(pipeline, client_factory=None):
    router = APIRouter(prefix='/v1/pyrus', tags=['Pyrus integration'])

    @router.post('/process')
    def process(body: ProcessRequest):
        config = PyrusConfig.from_environment()
        mapping = load_mapping(os.getenv('PYRUS_MAPPING_PATH'))
        with (client_factory or PyrusClient)(config) as client:
            return PyrusService(client, pipeline, mapping).process(body.mode)

    @router.post('/preview')
    def preview(body: OfflinePreview):
        # Offline preview accepts normalized OCR results and never writes to Pyrus.
        try:
            return plan_updates(body.task, body.form,
                                [d.model_dump() for d in body.documents],
                                load_mapping(os.getenv('PYRUS_MAPPING_PATH')))
        except (KeyError, TypeError, AttributeError):
            raise PipelineError('invalid_snapshot', 'Некорректная структура формы или задачи', 422) from None

    return router
