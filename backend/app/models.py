"""Database tables. Every model must be importable from here so Alembic can see it."""

import uuid
from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    String,
    Time,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.countries import CountryCode, CurrencyCode, Language
from app.db import Base


class Role(StrEnum):
    CUSTOMER = "customer"
    COURIER = "courier"
    ADMIN = "admin"


def _enum(enum: type[StrEnum], length: int) -> Enum:
    """Stored as its value in a VARCHAR with a CHECK constraint, so adding a member needs no
    PostgreSQL enum migration."""
    return Enum(
        enum,
        native_enum=False,
        create_constraint=True,
        length=length,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class Vehicle(StrEnum):
    MOTORBIKE = "motorbike"
    CAR = "car"
    VAN = "van"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("capacity IS NULL OR capacity >= 1", name="capacity_positive"),
        CheckConstraint(
            "cost_per_hour_minor IS NULL OR cost_per_hour_minor >= 0", name="cost_per_hour_positive"
        ),
        CheckConstraint(
            "cost_per_km_minor IS NULL OR cost_per_km_minor >= 0", name="cost_per_km_positive"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Always stored lowercase, so lookups and the unique index ignore case.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    # None: the account can't log in with a password (demo accounts; later, social logins).
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role, 16), index=True)
    country_code: Mapped[CountryCode] = mapped_column(_enum(CountryCode, 2))
    language: Mapped[Language] = mapped_column(_enum(Language, 8))
    is_active: Mapped[bool] = mapped_column(default=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    # Couriers only: what they drive and how many packages fit in one route (no limit if None).
    vehicle: Mapped[Vehicle | None] = mapped_column(_enum(Vehicle, 16))
    plate: Mapped[str | None] = mapped_column(String(16))
    capacity: Mapped[int | None]
    # Couriers only: what an hour of work and a kilometer driven cost, in the country's minor
    # currency units, to work out the cost of each delivery; null when not set.
    cost_per_hour_minor: Mapped[int | None]
    cost_per_km_minor: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    """A logged-in browser. The cookie holds a random token; only its SHA-256 is stored, so a
    leaked database can't be used to log in."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ShipmentStatus(StrEnum):
    """Where a shipment stands, from the customer's order to the door."""

    # The customer created it; the package hasn't reached the warehouse yet.
    CREATED = "created"
    # In the warehouse, waiting for a courier.
    IN_WAREHOUSE = "in_warehouse"
    # On a courier's route, not started yet.
    ASSIGNED = "assigned"
    # The courier is on the way to this stop.
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    # The courier went and could not deliver; the event's reason says why.
    FAILED = "failed"


class ShipmentKind(StrEnum):
    """What the courier does at the stop: hand the package over, or collect it to bring it back."""

    DELIVERY = "delivery"
    # Collect a package at the address (a return from the recipient, or anything the customer
    # sends back) and bring it to the warehouse. "Delivered" then means collected.
    PICKUP = "pickup"


class PaymentMethod(StrEnum):
    """How the courier collected a cash-on-delivery amount."""

    CASH = "cash"
    TRANSFER = "transfer"


class FailureReason(StrEnum):
    NOBODY_HOME = "nobody_home"
    WRONG_ADDRESS = "wrong_address"
    REFUSED = "refused"
    PLACE_CLOSED = "place_closed"
    OTHER = "other"


class Shipment(Base):
    """A package (or several) going from a customer to a recipient inside one country.

    The id is a UUID so a client (such as the Android app) can create it offline and retry safely.
    `status`, `courier_id` and `stop` are the current state; `ShipmentEvent` is the history.
    """

    __tablename__ = "shipments"
    __table_args__ = (
        CheckConstraint("packages >= 1", name="packages_positive"),
        CheckConstraint("stop IS NULL OR stop >= 1", name="stop_positive"),
        CheckConstraint("window_end >= window_start", name="window_in_order"),
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="rating_in_range"),
        CheckConstraint("cod_minor IS NULL OR cod_minor > 0", name="cod_positive"),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="point_complete"),
        CheckConstraint("kind = 'delivery' OR cod_minor IS NULL", name="no_cash_on_pickup"),
        CheckConstraint("kind = 'delivery' OR NOT requires_adult", name="no_age_check_on_pickup"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    tracking_code: Mapped[str] = mapped_column(String(16), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    country_code: Mapped[CountryCode] = mapped_column(_enum(CountryCode, 2), index=True)
    recipient: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(String(200))
    district: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(40))
    window_start: Mapped[time] = mapped_column(Time)
    window_end: Mapped[time] = mapped_column(Time)
    packages: Mapped[int]
    notes: Mapped[str | None] = mapped_column(String(500))
    # The courier whose route it is on, and its position there from 1, once assigned.
    courier_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    stop: Mapped[int | None]
    # What the customer was quoted, in minor units of `currency`; None until rates exist.
    price_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[CurrencyCode] = mapped_column(_enum(CurrencyCode, 3))
    status: Mapped[ShipmentStatus] = mapped_column(_enum(ShipmentStatus, 24), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Four digits the customer passes to whoever receives the package; the courier asks for them
    # to close the delivery. None on shipments created before PINs existed, which don't ask.
    delivery_pin: Mapped[str | None] = mapped_column(String(4))
    # How the customer rated the delivery, 1 to 5, with an optional comment; None until rated.
    rating: Mapped[int | None]
    rating_comment: Mapped[str | None] = mapped_column(String(500))
    # When the recipient's details were erased, some days after the delivery; null until then.
    personal_data_erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the courier collects on delivery, in minor units of `currency`; null when nothing.
    cod_minor: Mapped[int | None] = mapped_column(BigInteger)
    # Where the courier put the package in the vehicle ("Atrás, estante 2"), to find it fast.
    vehicle_slot: Mapped[str | None] = mapped_column(String(40))
    # The day it's delivered (or collected), in the country's time zone.
    delivery_date: Mapped[date] = mapped_column(
        Date, index=True, server_default=func.current_date()
    )
    # The customer asked for it first: route optimization puts it before the others.
    urgent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # What the courier must collect to close the delivery, beyond who received it.
    requires_photo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    requires_signature: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Regulated goods: the courier confirms the recipient showed they are of age.
    requires_adult: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    kind: Mapped[ShipmentKind] = mapped_column(
        _enum(ShipmentKind, 16), default=ShipmentKind.DELIVERY, server_default="delivery"
    )
    # For a return: the delivered shipment it brings back.
    return_of_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("shipments.id"), index=True, unique=True
    )
    # When the courier scanned it into the vehicle at the warehouse; cleared if it goes back there.
    loaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Where the address is on the map, once a client geocoded it; the route optimizer uses it.
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)


class ShipmentEvent(Base):
    """One change of status. Events are only added, except that a courier can take back their own
    last delivered or failed mark. `position` numbers them from 1 per shipment, so two changes
    racing for the same shipment can't both be saved."""

    __tablename__ = "shipment_events"
    __table_args__ = (
        UniqueConstraint("shipment_id", "position"),
        CheckConstraint(
            "(status = 'failed') = (reason IS NOT NULL)", name="reason_only_on_failure"
        ),
        CheckConstraint(
            "status = 'delivered' OR received_by IS NULL", name="received_only_on_delivery"
        ),
        # A failed visit may keep where the courier was and a photo, as a record that they went.
        CheckConstraint(
            "status IN ('delivered', 'failed') OR latitude IS NULL",
            name="location_on_delivery_or_failure",
        ),
        CheckConstraint(
            "status = 'delivered' OR signature_type IS NULL", name="signature_only_on_delivery"
        ),
        CheckConstraint(
            "status IN ('delivered', 'failed') OR photo_type IS NULL",
            name="photo_on_delivery_or_failure",
        ),
        CheckConstraint(
            "status = 'delivered' OR payment_method IS NULL", name="payment_only_on_delivery"
        ),
    )

    # Chosen by the client for courier actions, so a retried request isn't applied twice.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("shipments.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    status: Mapped[ShipmentStatus] = mapped_column(_enum(ShipmentStatus, 24))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    by_role: Mapped[Role] = mapped_column(_enum(Role, 16))
    by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # The courier the event is about: who did it, who it was assigned to, or whose route it left.
    courier_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reason: Mapped[FailureReason | None] = mapped_column(_enum(FailureReason, 24))
    # Proof of delivery: who received it, and where the phone was if the courier shared it (also
    # kept on a failed visit).
    received_by: Mapped[str | None] = mapped_column(String(120))
    # On a delivery that required it: the courier saw that the recipient is of age.
    adult_checked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    accuracy_m: Mapped[float | None] = mapped_column(Float)
    # The proof's files, kept by the proof storage under "<event id>/<kind>"; the media type when
    # there is one.
    photo_type: Mapped[str | None] = mapped_column(String(16))
    # On the delivery of a cash-on-delivery shipment: how the amount was collected.
    payment_method: Mapped[PaymentMethod | None] = mapped_column(_enum(PaymentMethod, 16))
    signature_type: Mapped[str | None] = mapped_column(String(16))

    @property
    def has_photo(self) -> bool:
        return self.photo_type is not None

    @property
    def has_signature(self) -> bool:
        return self.signature_type is not None


class ShipmentMessage(Base):
    """A message about one shipment, between its customer, its courier and the admins of its
    country: whoever can see the shipment can read and write them. Messages are only added."""

    __tablename__ = "shipment_messages"
    __table_args__ = (Index("ix_shipment_messages_shipment_created", "shipment_id", "created_at"),)

    # Chosen by the client, so a message sent again after a lost answer is saved once.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_role: Mapped[Role] = mapped_column(_enum(Role, 16))
    # As it was when written, so the conversation reads the same if the account changes.
    author_name: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Zone(Base):
    """A part of a country's city made of districts, with the courier who usually covers it. The
    admin uses it to put the day's shipments on routes in one go."""

    __tablename__ = "zones"
    __table_args__ = (UniqueConstraint("country_code", "name", name="uq_zones_country_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    country_code: Mapped[CountryCode] = mapped_column(_enum(CountryCode, 2))
    name: Mapped[str] = mapped_column(String(80))
    courier_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ZoneDistrict(Base):
    """One district of a zone. A district belongs to one zone of its country at most; `key` is
    the name without case or accents, so "Nuñez" and "NUÑEZ" are the same district."""

    __tablename__ = "zone_districts"
    __table_args__ = (
        UniqueConstraint("country_code", "key", name="uq_zone_districts_country_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id", ondelete="CASCADE"), index=True)
    country_code: Mapped[CountryCode] = mapped_column(_enum(CountryCode, 2))
    key: Mapped[str] = mapped_column(String(120))
    # As the admin typed it.
    name: Mapped[str] = mapped_column(String(120))


class Shift(Base):
    """A courier's working day, from when they start to when they end it, with the vehicle's
    odometer at both ends when they note it."""

    __tablename__ = "shifts"
    __table_args__ = (
        CheckConstraint(
            "end_km IS NULL OR start_km IS NULL OR end_km >= start_km", name="km_forward"
        ),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ends_after_start"),
        # One shift open at a time per courier.
        Index(
            "uq_shifts_one_open_per_courier",
            "courier_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        Index("ix_shifts_courier_started", "courier_id", "started_at"),
    )

    # Chosen by the client, so a start sent again after a lost answer is saved once.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    courier_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    country_code: Mapped[CountryCode] = mapped_column(_enum(CountryCode, 2))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_km: Mapped[int | None]
    end_km: Mapped[int | None]


class PrivacySettings(Base):
    """How long a country keeps the recipients' details after a delivery: past it, names,
    addresses, phones, instructions, proofs and messages are erased. Null keeps them."""

    __tablename__ = "privacy_settings"
    __table_args__ = (
        CheckConstraint(
            "retention_days IS NULL OR retention_days BETWEEN 1 AND 3650", name="retention_range"
        ),
    )

    country_code: Mapped[CountryCode] = mapped_column(_enum(CountryCode, 2), primary_key=True)
    retention_days: Mapped[int | None]


class Webhook(Base):
    """A URL of a customer's (an online store's) that hears when their shipments change."""

    __tablename__ = "webhooks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    # Signs every call, so the store can tell it came from ParcelFlow.
    secret: Mapped[str] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # How the last call went: the answer's status, or why nothing answered.
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[int | None]
    last_error: Mapped[str | None] = mapped_column(String(200))
