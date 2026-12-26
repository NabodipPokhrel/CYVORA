from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, LargeBinary, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AppMetadata(Base):
    __tablename__ = "app_metadata"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(255), nullable=False)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('consumer', 'business', 'admin')", name="valid_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)


class ConsumerProfile(Base):
    __tablename__ = "consumer_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)


class BusinessProfile(Base):
    __tablename__ = "business_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)


class AuthSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[int] = mapped_column(Integer, index=True, nullable=False)


# Part 4 tables are additive: no destructive alterations to Part 1–3 data.


class BusinessListing(Base):
    __tablename__ = "business_listings"
    user_id: Mapped[int] = mapped_column(ForeignKey("business_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    province: Mapped[str] = mapped_column(String(40), nullable=False)
    district: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(String(600), nullable=False)
    offerings: Mapped[str] = mapped_column(String(400), nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    first_published_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[int] = mapped_column(Integer, nullable=False)


class BusinessSubscription(Base):
    __tablename__ = "business_subscriptions"
    __table_args__ = (CheckConstraint("plan IN ('basic','premium','growth')", name="valid_plan"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("business_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    plan: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_npr: Mapped[int] = mapped_column(Integer, nullable=False)
    purchased_at: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)


class TrustApplication(Base):
    __tablename__ = "trust_applications"
    __table_args__ = (CheckConstraint("status IN ('draft','submitted','under_review','identity_verified','documents_verified','active','rejected','suspended')", name="valid_trust_status"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("business_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    business_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    province: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    district: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    submitted_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passport_code: Mapped[str | None] = mapped_column(String(43), unique=True, nullable=True)
    review_note: Mapped[str] = mapped_column(String(500), default="", nullable=False)


class TrustDocument(Base):
    __tablename__ = "trust_documents"
    __table_args__ = (UniqueConstraint("user_id","kind",name="one_document_per_kind"),
                      CheckConstraint("kind IN ('identity','registration')",name="valid_document_kind"))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("trust_applications.user_id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    mime: Mapped[str] = mapped_column(String(40), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, nullable=False)
    uploaded_at: Mapped[int] = mapped_column(Integer, nullable=False)


class ReviewEvent(Base):
    __tablename__ = "trust_review_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("trust_applications.user_id", ondelete="CASCADE"), index=True, nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)


class BusinessPromotion(Base):
    __tablename__ = "business_promotions"
    user_id: Mapped[int] = mapped_column(ForeignKey("business_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    headline: Mapped[str] = mapped_column(String(100), nullable=False)
    message: Mapped[str] = mapped_column(String(240), nullable=False)
    amount_npr: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    started_at: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)


# Part 5 — additive privacy-minimizing community safety models.
class CommunityReport(Base):
    __tablename__ = "community_reports"
    __table_args__ = (CheckConstraint("status IN ('pending','approved','rejected')", name="valid_report_status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("consumer_profiles.user_id", ondelete="CASCADE"), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(25), nullable=False)
    province: Mapped[str] = mapped_column(String(40), nullable=False)
    district: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False, index=True)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewed_at: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CommunityReportQuota(Base):
    __tablename__ = "community_report_quotas"
    user_id: Mapped[int] = mapped_column(ForeignKey("consumer_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


class SafetyConnection(Base):
    __tablename__ = "safety_connections"
    __table_args__ = (CheckConstraint("kind IN ('trusted','family')",name="valid_safety_kind"),
                      CheckConstraint("member_id IS NULL OR creator_id != member_id",name="no_self_link"))
    id: Mapped[int] = mapped_column(primary_key=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("consumer_profiles.user_id",ondelete="CASCADE"), index=True,nullable=False)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("consumer_profiles.user_id",ondelete="CASCADE"),index=True,nullable=True)
    kind: Mapped[str] = mapped_column(String(12),nullable=False)
    invite_digest: Mapped[str | None] = mapped_column(String(64),unique=True,nullable=True)
    expires_at: Mapped[int] = mapped_column(Integer,nullable=False)
    created_at: Mapped[int] = mapped_column(Integer,nullable=False)
    accepted_at: Mapped[int | None] = mapped_column(Integer,nullable=True)


class SafetyNotice(Base):
    __tablename__ = "safety_notices"
    __table_args__ = (CheckConstraint("sender_id != recipient_id",name="different_notice_accounts"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("safety_connections.id",ondelete="CASCADE"),index=True,nullable=False)
    sender_id: Mapped[int] = mapped_column(ForeignKey("consumer_profiles.user_id",ondelete="CASCADE"),index=True,nullable=False)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("consumer_profiles.user_id",ondelete="CASCADE"),index=True,nullable=False)
    kind: Mapped[str] = mapped_column(String(25),nullable=False)
    created_at: Mapped[int] = mapped_column(Integer,nullable=False)
    read_at: Mapped[int | None] = mapped_column(Integer,nullable=True)


# Part 6 – private structured customer feedback (not public reviews).
class BusinessFeedback(Base):
    __tablename__ = "business_feedback"
    __table_args__ = (
        UniqueConstraint("business_id", "consumer_id", name="one_feedback_per_pair"),
        CheckConstraint("rating >= 1 AND rating <= 5", name="feedback_rating_range"),
        CheckConstraint("category IN ('general','delivery','product','billing','communication')", name="feedback_category"),
        CheckConstraint("response IN ('pending','acknowledged','reviewing','addressed')", name="feedback_response"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business_profiles.user_id", ondelete="CASCADE"), index=True, nullable=False)
    consumer_id: Mapped[int] = mapped_column(ForeignKey("consumer_profiles.user_id", ondelete="CASCADE"), index=True, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    response: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer, nullable=False)
