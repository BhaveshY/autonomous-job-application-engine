from ajae.matching import MatchingAgent
from ajae.models import CandidateProfile, Job


def test_matching_is_deterministic_and_ranks_best_fit_first() -> None:
    profile = CandidateProfile(
        name="Alex",
        location="Remote",
        summary="Python engineer building APIs and data pipelines.",
        skills=["Python", "PostgreSQL", "API integrations", "pytest"],
    )
    jobs = [
        Job(
            id="frontend",
            title="Frontend Designer",
            company="Design Co",
            description="Figma prototypes and user research.",
            required_skills=["Figma"],
        ),
        Job(
            id="backend",
            title="Python Platform Engineer",
            company="Data Co",
            location="Remote",
            description="Python services, PostgreSQL, API integrations, and pytest.",
            required_skills=["Python", "PostgreSQL", "pytest"],
        ),
    ]

    agent = MatchingAgent()
    first = agent.rank(profile, jobs)
    second = agent.rank(profile, jobs)

    assert [result.to_dict() for result in first] == [result.to_dict() for result in second]
    assert first[0].job_id == "backend"
    assert first[0].score > first[1].score
    assert first[0].matched_skills == ["Python", "PostgreSQL", "API integrations", "pytest"]
