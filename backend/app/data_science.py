"""Read-only Data Science Studio endpoints for datasets/dataset_project.csv and multi-dataset registry.

Strictly separated from operational business ledgers and model training state.
"""
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from .shared import D, U
from .data_science_core import (
    _file_sha256,
    get_cleaning_report,
    get_eda,
    get_feature_selection,
    get_overview,
    get_pca,
    get_transformations,
)
from .dataset_registry import (
    get_dataset_comparison,
    get_harmonized_eda,
    load_harmonized_dataset,
    register_dataset_record,
    serialize_registry_record,
    sync_default_datasets,
)

router = APIRouter(prefix='/api/v1/data-science')


@router.get('/overview')
def overview(
    user: U,
    currency: str = Query('ALL'),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=5, le=50),
):
    try:
        return get_overview(currency=currency, page=page, page_size=page_size)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get('/cleaning')
def cleaning(user: U):
    try:
        return get_cleaning_report()
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))


@router.get('/cleaning/report')
def download_cleaning_report(user: U):
    try:
        report = get_cleaning_report()
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    payload = json.dumps(report, indent=2)
    return Response(
        content=payload,
        media_type='application/json',
        headers={
            'Content-Disposition': 'attachment; filename="cashpilot-data-cleaning-report.json"'
        },
    )


@router.get('/eda')
def eda(user: U, currency: str = Query('USD')):
    try:
        return get_eda(currency=currency)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get('/transformations')
def transformations(user: U, currency: str = Query('USD')):
    try:
        return get_transformations(currency=currency)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get('/feature-selection')
def feature_selection(
    user: U,
    currency: str = Query('USD'),
    selected: str | None = Query(None),
):
    selected_list = (
        [item.strip() for item in selected.split(',') if item.strip()]
        if selected
        else None
    )
    try:
        return get_feature_selection(currency=currency, selected_features=selected_list)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get('/pca')
def pca(user: U, currency: str = Query('USD')):
    try:
        return get_pca(currency=currency)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


class DuplicateCheckRequest(BaseModel):
    dataset_key: str = Field(min_length=1, max_length=64)
    sha256: str | None = Field(default=None, min_length=64, max_length=64)
    file_path: str | None = None


@router.get('/registry')
def dataset_registry(user: U, session: D):
    return sync_default_datasets(session)


@router.post('/registry/check-duplicate')
def check_duplicate_registration(req: DuplicateCheckRequest, user: U, session: D):
    sync_default_datasets(session)
    if req.sha256:
        sha = req.sha256.lower().strip()
        from sqlalchemy import select
        from .dataset_registry import DatasetRegistryRecord
        existing = session.scalar(select(DatasetRegistryRecord).where(DatasetRegistryRecord.sha256 == sha))
        if existing is not None:
            raise HTTPException(409, f'Duplicate SHA-256 rejected: matches registered dataset "{existing.dataset_key}".')
        return {'duplicate': False, 'sha256': sha}
    if req.file_path:
        p = Path(req.file_path)
        if not p.exists():
            raise HTTPException(404, f'File not found: {p}')
        try:
            rec = register_dataset_record(session, req.dataset_key, custom_path=p)
            return {'duplicate': False, 'registered': serialize_registry_record(rec)}
        except ValueError as e:
            raise HTTPException(409, str(e))
    raise HTTPException(422, 'Provide sha256 or file_path to check.')


@router.get('/compare')
def compare_datasets(user: U, session: D):
    return get_dataset_comparison(session)


@router.get('/datasets/{dataset_key}/eda')
def harmonized_dataset_eda(
    dataset_key: str,
    user: U,
    currency: str | None = Query(None),
):
    try:
        return get_harmonized_eda(dataset_key, currency=currency)
    except KeyError as e:
        raise HTTPException(404, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get('/datasets/{dataset_key}/validation')
def harmonized_dataset_validation(dataset_key: str, user: U):
    try:
        loaded = load_harmonized_dataset(dataset_key)
        return {
            'dataset_key': loaded['dataset_key'],
            'filename': loaded['filename'],
            'sha256': loaded['sha256'],
            'schema_version': loaded['schema_version'],
            'schema_mapping': loaded['schema_mapping'],
            'validation_report': loaded['quality'],
        }
    except KeyError as e:
        raise HTTPException(404, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
