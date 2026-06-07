from ajae.cv import parse_cv_text


def test_parse_cv_extracts_profile_fields() -> None:
    profile = parse_cv_text(
        """# Jane Doe
jane@example.com
Location: Remote

## Summary
Python engineer focused on APIs.

## Skills
Python, FastAPI, pytest

## Experience
- Built API platforms.
"""
    )

    assert profile.name == "Jane Doe"
    assert profile.email == "jane@example.com"
    assert profile.location == "Remote"
    assert profile.skills == ["Python", "FastAPI", "pytest"]
    assert "Python engineer" in profile.summary
    assert profile.experience == ["Built API platforms."]
