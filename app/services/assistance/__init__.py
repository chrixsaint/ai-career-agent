"""Public exports for CV tailoring assistance services."""

from __future__ import annotations

from app.services.assistance.application_advice import (
    ApplicationAdviceResponse,
    ApplicationAdviceService,
    build_application_advice_prompt,
)
from app.services.assistance.cover_letter import (
    CoverLetterGenerationService,
    build_cover_letter_prompt,
)
from app.services.assistance.job_analysis import (
    ApplicationClaim,
    ApplicationSnapshot,
    ApplicationStatus,
    ApplicationStrategy,
    CompanyResearch,
    InterviewPreparation,
    JobCandidateMatch,
    JobRequirements,
    JobSnapshot,
    MatchedRequirement,
    MatchStatus,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile import (
    AchievementEntry,
    CareerTrack,
    CertificationEntry,
    ContactInformation,
    EducationEntry,
    EvidenceItem,
    EvidenceStrength,
    ExperienceEntry,
    LanguageEntry,
    MasterCandidateProfile,
    ProjectEntry,
    SkillCategory,
    SkillEntry,
    SkillProficiency,
    SourceType,
    TargetRolePreferences,
)
from app.services.assistance.profile_data import (
    MASTER_CANDIDATE_PROFILE,
    build_master_candidate_profile,
)
from app.services.assistance.tailoring import (
    CVTailoringItem,
    CVTailoringService,
    CVTailoringSuggestions,
    build_tailoring_prompt,
)

__all__ = [
    "CVTailoringItem",
    "CVTailoringService",
    "CVTailoringSuggestions",
    "ApplicationAdviceResponse",
    "ApplicationAdviceService",
    "build_application_advice_prompt",
    "CoverLetterGenerationService",
    "build_cover_letter_prompt",
    "build_tailoring_prompt",
    "AchievementEntry",
    "CareerTrack",
    "CertificationEntry",
    "ContactInformation",
    "EducationEntry",
    "EvidenceItem",
    "EvidenceStrength",
    "ExperienceEntry",
    "LanguageEntry",
    "MasterCandidateProfile",
    "ProjectEntry",
    "SkillCategory",
    "SkillEntry",
    "SkillProficiency",
    "SourceType",
    "TargetRolePreferences",
    "MASTER_CANDIDATE_PROFILE",
    "build_master_candidate_profile",
    "ApplicationClaim",
    "ApplicationSnapshot",
    "ApplicationStatus",
    "ApplicationStrategy",
    "CompanyResearch",
    "InterviewPreparation",
    "JobCandidateMatch",
    "JobRequirements",
    "JobSnapshot",
    "MatchStatus",
    "MatchedRequirement",
    "RequirementItem",
    "RequirementPriority",
]
