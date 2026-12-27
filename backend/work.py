"""The cost and time of the agent's work on each claim."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import exists, select, update

from backend.common import Statement, add, add_to_claim, now
from backend.database import model_calls, runs, work
from backend.models import (
    LARGEST_ID,
    FinishWorkRequest,
    Id,
    ModelCall,
    ModelCallRequest,
    StartWorkRequest,
    Work,
)

router = APIRouter(prefix="/api")
WorkId = Annotated[int, Path(ge=1, le=LARGEST_ID)]


@router.post("/claims/{claim_id}/work", operation_id="start_work")
def start_work(claim_id: Id, request: StartWorkRequest, db: Statement) -> Work:
    """Record that the agent picked up a claim, in a run or in none."""
    run_id = request.run_id
    known = select(exists().where(runs.c.run_id == run_id))
    if run_id is not None and not db.execute(known).scalar_one():
        raise HTTPException(404, f"Run {run_id} not found")
    row = add_to_claim(db, claim_id, work, run_id=run_id, started_at=now())
    return Work(**row)


@router.post("/work/{work_id}/model-calls", operation_id="record_model_call")
def record_model_call(
    work_id: WorkId, request: ModelCallRequest, db: Statement
) -> ModelCall:
    """Record a model call's tokens and cost, and the time the work has taken."""
    found = work.c.work_id == work_id
    row = add(db, model_calls, found, work, **request.model_dump())
    if row is None:
        raise HTTPException(404, f"Work {work_id} not found")
    return ModelCall(**row)


@router.post("/work/{work_id}/finish", operation_id="finish_work")
def finish_work(work_id: WorkId, request: FinishWorkRequest, db: Statement) -> Work:
    """Record how long the agent worked on a claim before it put it down."""
    row = db.execute(
        update(work)
        .where(work.c.work_id == work_id)
        .values(seconds=request.seconds)
        .returning(work)
    )
    found = row.mappings().one_or_none()
    if found is None:
        raise HTTPException(404, f"Work {work_id} not found")
    return Work(**found)
