"""Local-only orchestration. Run with uvicorn src.api.app:app on loopback.

Owner acknowledgement is a local trust boundary, not hosted authentication.
No live profile or personal snippet is cached in application state.
"""

import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException

from src.api.boundary import ServingBoundary
from src.api.models import (
    GraphResponse,
    ImportRequest,
    ImportResponse,
    MentorRequest,
    MentorResponse,
    PracticeRequest,
    PracticeResponse,
    ProfileRequest,
    TemplateRequest,
)
from src.data.catalog import read_sqlite
from src.data.models import SERVING_CATALOG_VERSION, SERVING_TAXONOMY_VERSION, Problem
from src.data.personal_code import (
    PersonalCodeError,
    TemplateSearch,
    import_accepted_code,
    retrieve_templates,
)
from src.data.solved import (
    SolvedList,
    SolvedListError,
    fetch_public_solved,
    read_solved_fixture,
)
from src.data.validation import load_serving_taxonomy
from src.knowledge_profile.diagnosis import diagnose_target
from src.knowledge_profile.prerequisite_graph import (
    SERVING_DEPENDENCIES,
    SERVING_GRAPH_VERSION,
    validate_dag,
)
from src.knowledge_profile.profile import KnowledgeProfile, build_profile
from src.mentor.grounded import (
    GroundedGenerationError,
    GroundedRetriever,
    generate_grounded_hint,
)
from src.mentor.guardrails import GuardrailError
from src.mentor.mentor import MentorGenerationError, ollama_generator, retrieve_hint
from src.mentor.providers import Provider, provider_from_env
from src.ranking.ranker import rank_problems, solved_problem_ids

ROOT = Path(__file__).resolve().parents[2]


def create_app(
    root: Path = ROOT,
    *,
    public_fetcher: Callable[..., SolvedList] = fetch_public_solved,
    provider_factory: Callable[[], Provider | None] = provider_from_env,
    retriever_factory: Callable[[Path, tuple[Problem, ...]], GroundedRetriever] | None = None,
) -> FastAPI:
    """Load validated local snapshots at startup; injectable public I/O for tests."""

    serving_mode = os.getenv("LKS_SERVING_MODE", "trusted_local")
    if serving_mode not in {"trusted_local", "demo_only"}:
        raise ValueError("LKS_SERVING_MODE must be trusted_local or demo_only")

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.taxonomy = load_serving_taxonomy(root)
        validate_dag(application.state.taxonomy, SERVING_DEPENDENCIES)
        application.state.catalog = read_sqlite(
            root / f"data/sample/catalog_{SERVING_CATALOG_VERSION}.sqlite3",
            application.state.taxonomy,
            version=SERVING_CATALOG_VERSION,
            taxonomy_version=SERVING_TAXONOMY_VERSION,
        )
        yield

    grounded_backend: dict[str, tuple[GroundedRetriever, Provider] | None] = {}

    def grounded() -> tuple[GroundedRetriever, Provider] | None:
        """Lazily build the cited-hint backend; None keeps hints deterministic."""
        if serving_mode != "trusted_local":
            return None  # demo mode never calls a model
        if "backend" not in grounded_backend:
            provider = provider_factory()
            if provider is None:
                grounded_backend["backend"] = None
            else:
                if retriever_factory is None:
                    from src.retrieval.service import load_grounded_retriever

                    factory = load_grounded_retriever
                else:
                    factory = retriever_factory
                grounded_backend["backend"] = (
                    factory(root, tuple(application.state.catalog)),
                    provider,
                )
        return grounded_backend["backend"]

    application = FastAPI(
        title="LeetCode Knowledge-Aware RAG & Socratic Mentor",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.add_middleware(ServingBoundary, serving_mode=serving_mode)

    def profile(source: ProfileRequest) -> KnowledgeProfile:
        if serving_mode == "demo_only" and source.mode != "demo":
            raise HTTPException(
                403, "Demo-only mode uses fixtures and never fetches public profiles."
            )
        try:
            solved = (
                read_solved_fixture(root / "data/sample/demo_solved_mvp-1.json")
                if source.mode == "demo"
                else public_fetcher(source.username, application.state.catalog)
            )
        except SolvedListError as exc:
            raise HTTPException(
                503, "Solved history unavailable; try demo mode or retry later."
            ) from exc
        return build_profile(
            solved,
            application.state.catalog,
            application.state.taxonomy,
            taxonomy_version=SERVING_TAXONOMY_VERSION,
        )

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/live")
    def live() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/ready")
    def ready():
        catalog = getattr(application.state, "catalog", None)
        if not catalog or not getattr(application.state, "taxonomy", None):
            raise HTTPException(503, "Catalog and taxonomy are not loaded.")
        return {
            "status": "ready",
            "serving_mode": serving_mode,
            "catalog_size": len(catalog),
            "catalog_version": SERVING_CATALOG_VERSION,
            "graph_version": SERVING_GRAPH_VERSION,
            "taxonomy_version": SERVING_TAXONOMY_VERSION,
        }

    @application.get("/catalog", response_model=tuple[Problem, ...])
    def catalog() -> tuple[Problem, ...]:
        return application.state.catalog

    @application.get("/concepts", response_model=list[str])
    def concepts() -> list[str]:
        return sorted(application.state.taxonomy)

    @application.get("/concept-graph", response_model=GraphResponse)
    def concept_graph() -> GraphResponse:
        return GraphResponse(
            version=SERVING_GRAPH_VERSION, prerequisites=SERVING_DEPENDENCIES
        )

    @application.post("/mentor", response_model=MentorResponse)
    def mentor(request: MentorRequest) -> MentorResponse:
        target = next(
            (
                p
                for p in application.state.catalog
                if p.problem_id == request.problem_id
            ),
            None,
        )
        if target is None:
            raise HTTPException(404, "Target problem is outside the local catalog")
        try:
            model = (
                os.environ.get("LKS_OLLAMA_MODEL")
                if serving_mode == "trusted_local"
                else None
            )
            generator = (
                ollama_generator(
                    os.environ.get("LKS_OLLAMA_URL", "http://127.0.0.1:11434"), model
                )
                if model
                else None
            )
            hint = retrieve_hint(
                target,
                request.question,
                request.level,
                application.state.taxonomy,
                generator=generator,
            )
        except MentorGenerationError as exc:
            raise HTTPException(
                503, "Local model is unavailable; clear model settings or retry later."
            ) from exc
        except GuardrailError as exc:
            raise HTTPException(422, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        # The deterministic hint above has already applied every input check
        # (including the topic check), so only validated questions reach a model.
        try:
            backend = grounded()
        except Exception as exc:  # misconfiguration or a missing/stale index
            raise HTTPException(
                503, "Grounded hints are unavailable; run `make index` or clear LKS_GENERATOR."
            ) from exc
        if backend is None:
            return MentorResponse(**hint.__dict__)
        retriever, provider = backend
        try:
            grounded_hint = generate_grounded_hint(
                request.question, request.level, retriever, provider, target
            )
        except GuardrailError as exc:
            raise HTTPException(422, str(exc)) from exc
        except GroundedGenerationError:
            # Provider down or out of quota: serve the deterministic hint instead.
            return MentorResponse(
                **{**hint.__dict__, "generation_mode": "deterministic-fallback"}
            )
        if not grounded_hint.safe:
            raise HTTPException(422, grounded_hint.blocked_reason)
        concepts = tuple(
            dict.fromkeys(
                concept
                for source in grounded_hint.sources
                for concept in retriever.index.get(source.chunk_id).concepts
            )
        )
        cited = {s.chunk_id: s.text for s in grounded_hint.sources}
        return MentorResponse(
            problem_id=target.problem_id,
            title=target.title,
            level=grounded_hint.level,
            level_name=grounded_hint.level_name,
            hint=grounded_hint.hint,
            retrieved_concepts=concepts,
            retrieved_evidence=tuple(
                f"{chunk_id}: {cited[chunk_id]}" for chunk_id in grounded_hint.citations
            ),
            generation_mode=f"grounded-{grounded_hint.provider}",
            citations=grounded_hint.citations,
        )

    @application.post("/profiles", response_model=KnowledgeProfile)
    def profiles(request: ProfileRequest) -> KnowledgeProfile:
        return profile(request)

    @application.post("/practice", response_model=PracticeResponse)
    def practice(request: PracticeRequest) -> PracticeResponse:
        unknown = set(request.concepts) - application.state.taxonomy
        if unknown:
            raise HTTPException(422, "Use only concept IDs from /concepts")
        target = None
        if request.target_problem_id is not None:
            target = next(
                (
                    p
                    for p in application.state.catalog
                    if p.problem_id == request.target_problem_id
                ),
                None,
            )
            if target is None:
                raise HTTPException(404, "Target problem is outside the local catalog")
        learner = profile(request.source)
        diagnosis = (
            diagnose_target(
                target,
                learner,
                application.state.catalog,
                application.state.taxonomy,
                path_limit=request.limit,
            )
            if target
            else None
        )
        candidates = application.state.catalog
        if request.concepts:
            candidates = tuple(problem for problem in candidates if problem.concepts)
        recommendations = rank_problems(
            candidates,
            request.query,
            concepts=tuple(request.concepts),
            difficulty=request.difficulty,
            profile=learner,
            # Practice suggestions should be new problems, not ones already solved.
            exclude_problem_ids=solved_problem_ids(learner)
            | frozenset(learner.solved_without_concepts),
            limit=request.limit,
        )
        return PracticeResponse(
            profile=learner, recommendations=recommendations, diagnosis=diagnosis
        )

    def authorize(acknowledged: bool) -> None:
        if serving_mode == "demo_only":
            raise HTTPException(
                404, "Personal code endpoints are disabled in demo-only mode."
            )
        if not acknowledged:
            raise HTTPException(
                403, "Explicit owner authorization is required for personal code access"
            )

    @application.post(
        "/personal/import",
        response_model=ImportResponse,
        include_in_schema=serving_mode == "trusted_local",
    )
    def import_code(request: ImportRequest) -> ImportResponse:
        authorize(request.owner_authorized)
        # Only relative paths within raw are accepted; domain code resolves and
        # checks containment again, including symlink and '..' escapes.
        source = Path(request.source)
        if source.is_absolute() or source.drive:
            raise HTTPException(422, "Source must be a relative path inside data/raw")
        try:
            count = import_accepted_code(
                request.owner,
                root / "data/raw" / source,
                root / "data",
                owner_authorized=True,
            )
        except PersonalCodeError as exc:
            raise HTTPException(422, str(exc)) from exc
        return ImportResponse(imported=count)

    @application.post(
        "/personal/templates",
        response_model=TemplateSearch,
        include_in_schema=serving_mode == "trusted_local",
    )
    def templates(request: TemplateRequest) -> TemplateSearch:
        authorize(request.owner_authorized)
        try:
            return retrieve_templates(
                request.owner,
                request.query,
                application.state.catalog,
                root / "data",
                taxonomy_ids=application.state.taxonomy,
            )
        except PersonalCodeError as exc:
            raise HTTPException(422, str(exc)) from exc

    return application


app = create_app()
