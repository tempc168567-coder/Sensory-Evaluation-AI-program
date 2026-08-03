from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .models import DesignMatrix, Deployment, Question, QuestionOption, StudySample, StudyVersion


class StudyVersionRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def list(self, study_id: UUID) -> list[StudyVersion]:
        stmt = (
            select(StudyVersion)
            .where(StudyVersion.study_id == study_id)
            .order_by(StudyVersion.version_no)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get(self, version_id: UUID) -> StudyVersion | None:
        return await self.db.get(StudyVersion, version_id)

    async def get_by_study_and_no(self, study_id: UUID, version_no: int) -> StudyVersion | None:
        stmt = select(StudyVersion).where(
            StudyVersion.study_id == study_id,
            StudyVersion.version_no == version_no,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def create(self, version: StudyVersion) -> StudyVersion:
        self.db.add(version)
        await self.db.flush()
        return version

    async def max_version_no(self, study_id: UUID) -> int:
        stmt = select(StudyVersion.version_no).where(StudyVersion.study_id == study_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return max(rows, default=0)


class QuestionRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def list(self, version_id: UUID) -> list[Question]:
        stmt = (
            select(Question)
            .where(Question.study_version_id == version_id)
            .order_by(Question.order_no)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        # load options
        for q in rows:
            await self.db.refresh(q, ["options"])
        return rows

    async def get(self, question_id: UUID) -> Question | None:
        q = await self.db.get(Question, question_id)
        if q:
            await self.db.refresh(q, ["options"])
        return q

    async def create(self, question: Question) -> Question:
        self.db.add(question)
        await self.db.flush()
        await self.db.refresh(question, ["options"])
        return question

    async def delete(self, question: Question) -> None:
        await self.db.delete(question)
        await self.db.flush()


class StudySampleRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def list(self, version_id: UUID) -> list[StudySample]:
        stmt = (
            select(StudySample)
            .where(StudySample.study_version_id == version_id)
            .order_by(StudySample.display_order)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get(self, sample_id: UUID) -> StudySample | None:
        return await self.db.get(StudySample, sample_id)

    async def create(self, ss: StudySample) -> StudySample:
        self.db.add(ss)
        await self.db.flush()
        return ss

    async def delete(self, ss: StudySample) -> None:
        await self.db.delete(ss)
        await self.db.flush()


class DesignMatrixRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def list(self, version_id: UUID) -> list[DesignMatrix]:
        stmt = select(DesignMatrix).where(DesignMatrix.study_version_id == version_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def create(self, dm: DesignMatrix) -> DesignMatrix:
        self.db.add(dm)
        await self.db.flush()
        return dm


class DeploymentRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def list_by_version(self, study_version_id: UUID) -> list[Deployment]:
        stmt = (
            select(Deployment)
            .where(Deployment.study_version_id == study_version_id)
            .order_by(Deployment.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get(self, deployment_id: UUID) -> Deployment | None:
        return await self.db.get(Deployment, deployment_id)

    async def get_by_token(self, token: str) -> Deployment | None:
        stmt = select(Deployment).where(Deployment.access_token == token)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def create(self, dep: Deployment) -> Deployment:
        self.db.add(dep)
        await self.db.flush()
        return dep

    async def count_sessions(self, deployment_id: UUID) -> int:
        stmt = text("SELECT count(*) FROM sessions WHERE deployment_id = :dep_id")
        return (await self.db.execute(stmt, {"dep_id": str(deployment_id)})).scalar_one()

    async def delete(self, dep: Deployment) -> None:
        await self.db.delete(dep)
        await self.db.flush()
