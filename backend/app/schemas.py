import uuid
from datetime import date, datetime, time
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.countries import CountryCode, CurrencyCode, Language
from app.models import (
    FailureReason,
    PaymentMethod,
    Role,
    ShipmentKind,
    ShipmentStatus,
    Vehicle,
)

# Error codes in `detail`: the frontend shows a translated message for each.
ErrorCode = Literal[
    "invalid_credentials",
    "email_taken",
    "not_authenticated",
    "forbidden",
    "demo_disabled",
    "demo_account_missing",
    "shipment_not_found",
    "shipment_id_taken",
    "event_id_taken",
    "invalid_transition",
    "courier_not_found",
    "courier_full",
    "cannot_undo",
    "concurrent_change",
    "proof_not_found",
    "proof_too_large",
    "proof_type",
    "message_id_taken",
    "wrong_pin",
    "not_delivered",
    "cannot_reschedule",
    "payment_required",
    "not_on_route",
    "tracking_not_found",
    "already_returning",
    "date_out_of_range",
    "adult_check_required",
    "zone_not_found",
    "zone_name_taken",
    "district_taken",
    "shift_open",
    "shift_not_found",
    "shift_closed",
    "odometer_back",
    "no_retention",
    "webhook_url",
    "too_many_webhooks",
    "webhook_not_found",
]


class HealthRead(BaseModel):
    status: Literal["ok"]


def _lowercase(value: str) -> str:
    return value.lower()


def _text(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


Text40 = Annotated[str, _text(40)]
Text120 = Annotated[str, _text(120)]
Text200 = Annotated[str, _text(200)]
Text500 = Annotated[str, _text(500)]
Text16 = Annotated[str, _text(16)]
Text1000 = Annotated[str, _text(1000)]


Email = Annotated[EmailStr, AfterValidator(_lowercase)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
# Length is what matters (NIST SP 800-63B): no composition rules.
Password = Annotated[str, Field(min_length=10, max_length=128)]


class SignupCreate(BaseModel):
    """Self sign-up: always creates a customer."""

    email: Email
    full_name: FullName
    password: Password
    country_code: CountryCode
    language: Language


class LoginCreate(BaseModel):
    email: Email
    # Not length-checked: a wrong password must get the same answer as any other.
    password: str = Field(max_length=128)


class DemoLoginCreate(BaseModel):
    role: Role
    country_code: CountryCode


class UserCreate(SignupCreate):
    """An admin creates an account with any role (couriers and admins can't sign up)."""

    role: Role
    # Couriers only.
    vehicle: Vehicle | None = None
    plate: Text16 | None = None
    capacity: int | None = Field(default=None, ge=1, le=10_000)
    cost_per_hour_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    cost_per_km_minor: int | None = Field(default=None, ge=0, le=100_000_000)

    @model_validator(mode="after")
    def _vehicle_only_for_couriers(self) -> Self:
        costs = self.cost_per_hour_minor is not None or self.cost_per_km_minor is not None
        if self.role != Role.COURIER and (self.vehicle or self.plate or self.capacity or costs):
            raise ValueError("only couriers have a vehicle")
        return self


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    country_code: CountryCode
    language: Language
    is_active: bool
    is_demo: bool
    vehicle: Vehicle | None
    plate: str | None
    capacity: int | None
    cost_per_hour_minor: int | None = None
    cost_per_km_minor: int | None = None
    created_at: datetime


class CourierCostsUpdate(BaseModel):
    """What an hour of a courier's work and a kilometer driven cost, in minor units; null clears."""

    model_config = ConfigDict(extra="forbid")

    cost_per_hour_minor: int | None = Field(ge=0, le=100_000_000)
    cost_per_km_minor: int | None = Field(ge=0, le=100_000_000)


class DemoAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: Role
    country_code: CountryCode
    full_name: str


class ErrorRead(BaseModel):
    detail: ErrorCode


class TokenRead(BaseModel):
    """A session for a native client, which sends `access_token` as `Authorization: Bearer`."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserRead


class ShipmentCreate(BaseModel):
    """A customer sends a package. It stays in the customer's country, priced in its currency."""

    # Optional id chosen by the client: sending the same request again returns the same shipment.
    id: uuid.UUID | None = None
    recipient: Text120
    address: Text200
    district: Text120
    city: Text120
    phone: Text40 | None = None
    window_start: time
    window_end: time
    packages: int = Field(ge=1, le=99)
    notes: Text500 | None = None
    # Cash on delivery: what the courier collects from the recipient, in minor units of the
    # customer's currency (centavos for ARS). Absent when the recipient pays nothing.
    cod_minor: int | None = Field(default=None, gt=0, le=100_000_000_000)
    # A pickup: the courier collects the package at the address and brings it to the warehouse.
    kind: ShipmentKind = ShipmentKind.DELIVERY
    # The day to deliver it, from today up to 60 days ahead in the customer's country; today
    # when absent.
    delivery_date: date | None = None
    urgent: bool = False
    requires_photo: bool = False
    requires_signature: bool = False
    # For regulated goods: the courier checks the recipient is of age. Not on a pickup.
    requires_adult: bool = False

    @model_validator(mode="after")
    def _window_in_order(self) -> Self:
        if self.window_end < self.window_start:
            raise ValueError("window_end is before window_start")
        if self.kind == ShipmentKind.PICKUP and self.cod_minor is not None:
            raise ValueError("a pickup collects no cash")
        if self.kind == ShipmentKind.PICKUP and self.requires_adult:
            raise ValueError("a pickup hands nothing over, so there is no age to check")
        return self


class ReturnCreate(BaseModel):
    """The customer asks for a delivered shipment to be collected back from the recipient, at
    these hours."""

    window_start: time
    window_end: time
    notes: Text500 | None = None
    # The day of the visit; today when absent.
    delivery_date: date | None = None

    @model_validator(mode="after")
    def _window_in_order(self) -> Self:
        if self.window_end < self.window_start:
            raise ValueError("window_end is before window_start")
        return self


class AssignmentCreate(BaseModel):
    courier_id: int


class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)


class CourierActionCreate(BaseModel):
    """What the courier did with a stop on their route.

    `id` is chosen by the client and becomes the event's id: retrying the same action returns the
    shipment as it is, instead of applying it twice.
    """

    id: uuid.UUID
    action: Literal["start", "deliver", "fail", "retry"]
    # Only on a failure, and required there.
    reason: FailureReason | None = None
    # Only on a delivery, and required there: who received the package.
    received_by: Text120 | None = None
    # On a delivery or a failed visit, and optional: where the phone was.
    location: Location | None = None
    # When the courier did it, for a phone that sends it later; the server keeps it between the
    # shipment's previous event and now. Without it, the time it arrives.
    at: AwareDatetime | None = None
    # Only on a delivery: the four digits the recipient gave, when the shipment has a PIN.
    pin: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}$")] | None = None
    # Only on the delivery of a cash-on-delivery shipment, and required there: how it was paid.
    payment_method: PaymentMethod | None = None
    # Only on a delivery, and required (true) where the shipment requires an adult recipient.
    adult_checked: bool = False

    @model_validator(mode="after")
    def _fields_match_action(self) -> Self:
        if (self.action == "fail") != (self.reason is not None):
            raise ValueError("reason is required on a failure, and only there")
        if (self.action == "deliver") != (self.received_by is not None):
            raise ValueError("received_by is required on a delivery, and only there")
        if self.location is not None and self.action not in ("deliver", "fail"):
            raise ValueError("location is only kept on a delivery or a failed visit")
        if self.pin is not None and self.action != "deliver":
            raise ValueError("pin is only checked on a delivery")
        if self.payment_method is not None and self.action != "deliver":
            raise ValueError("payment_method is only kept on a delivery")
        if self.adult_checked and self.action != "deliver":
            raise ValueError("adult_checked is only kept on a delivery")
        return self


class ShipmentEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    status: ShipmentStatus
    at: datetime
    by_role: Role
    courier_id: int | None
    reason: FailureReason | None
    received_by: str | None
    latitude: float | None
    longitude: float | None
    accuracy_m: float | None
    has_photo: bool
    has_signature: bool
    payment_method: PaymentMethod | None = None
    adult_checked: bool = False


class SlotUpdate(BaseModel):
    """Where the courier put the package in the vehicle; null clears it."""

    vehicle_slot: Annotated[str, _text(40)] | None = None


class PointUpdate(BaseModel):
    """Where the shipment's address is on the map, as a client geocoded it."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class LoadUpdate(BaseModel):
    """The courier put the package in the vehicle (true) or took it out again (false)."""

    loaded: bool


class RouteOptimizationCreate(BaseModel):
    """Reorder the stops of a route that haven't started. A courier optimizes their own route
    and leaves `courier_id` out; an admin names the courier. `start` is where the courier is
    now; without it the route may begin at whichever stop suits best."""

    courier_id: int | None = None
    start: PointUpdate | None = None
    # The day whose stops to reorder; today in the courier's country when absent.
    delivery_date: date | None = None


class InstructionsUpdate(BaseModel):
    """What the courier should know to deliver: the bell, a gate code, where to leave it. Null
    clears them."""

    notes: Text500 | None = None


class RescheduleCreate(BaseModel):
    """The customer asks for another try after a failed delivery: new hours, and optionally new
    instructions (left as they were when absent)."""

    window_start: time
    window_end: time
    notes: Text500 | None = None
    # The day of the visit; today when absent.
    delivery_date: date | None = None

    @model_validator(mode="after")
    def _window_in_order(self) -> Self:
        if self.window_end < self.window_start:
            raise ValueError("window_end is before window_start")
        return self


class RatingCreate(BaseModel):
    """The customer rates a delivered shipment; rating it again replaces the earlier rating."""

    stars: int = Field(ge=1, le=5)
    comment: Text500 | None = None


class ShipmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tracking_code: str
    customer_id: int
    country_code: CountryCode
    recipient: str
    address: str
    district: str
    city: str
    phone: str | None
    window_start: time
    window_end: time
    packages: int
    notes: str | None
    courier_id: int | None
    stop: int | None
    price_minor: int | None
    currency: CurrencyCode
    status: ShipmentStatus
    created_at: datetime
    # Oldest first.
    history: list[ShipmentEventRead]
    # Only for its customer and the admins: the courier asks the recipient for it.
    delivery_pin: str | None = None
    # Whether the delivery needs the PIN; shipments made before PINs existed don't.
    pin_required: bool = False
    rating: int | None = None
    rating_comment: str | None = None
    # Cash on delivery, in minor units of `currency`; null when the recipient pays nothing.
    cod_minor: int | None = None
    vehicle_slot: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    kind: ShipmentKind = ShipmentKind.DELIVERY
    return_of_id: uuid.UUID | None = None
    delivery_date: date | None = None
    urgent: bool = False
    requires_photo: bool = False
    requires_signature: bool = False
    requires_adult: bool = False
    # When the courier scanned it into the vehicle; null until loaded.
    loaded_at: datetime | None = None
    # The shipment's conversation, so a list can show which ones have news.
    message_count: int = 0
    messages_from_others: int = 0
    last_message_at: datetime | None = None
    # On a route and not closed: how many of the courier's open stops come first that day.
    stops_before: int | None = None
    # When the recipient's details were erased after the delivery; null while they're kept.
    personal_data_erased_at: datetime | None = None


class RouteOptimizationRead(BaseModel):
    """The route in its new stop order, and how far it is in a straight line before and after,
    counting only the located stops that hadn't started."""

    shipments: list[ShipmentRead]
    meters_before: int
    meters_after: int
    # Stops without a point on the map: they keep going after the others, by their window.
    unlocated: int


class TrackingEventRead(BaseModel):
    """One step of a shipment as anyone with its tracking code sees it: no names, no proof."""

    status: ShipmentStatus
    at: datetime
    reason: FailureReason | None = None


class TrackingRead(BaseModel):
    """What the tracking code alone shows, so a recipient can follow a shipment without an
    account. It leaves out who sends and receives, the address, the phone, the PIN and the
    proof: only where it stands."""

    tracking_code: str
    status: ShipmentStatus
    # A pickup is collected at the address instead of delivered there.
    kind: ShipmentKind = ShipmentKind.DELIVERY
    district: str
    city: str
    window_start: time
    window_end: time
    packages: int
    # Open stops before this one on the courier's route, while it's on one.
    stops_before: int | None = None
    history: list[TrackingEventRead]


class MessageCreate(BaseModel):
    # Optional id chosen by the client: sending the same message again saves it once.
    id: uuid.UUID | None = None
    body: Text1000


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author_id: int | None
    author_role: Role
    author_name: str
    body: str
    created_at: datetime


class ZoneCreate(BaseModel):
    """A zone as the admin writes it: its name, its districts and, if any, its usual courier."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, _text(80)]
    districts: Annotated[list[Text120], Field(min_length=1, max_length=100)]
    courier_id: int | None = None


class ZoneRead(BaseModel):
    id: int
    name: str
    districts: list[str]
    courier_id: int | None
    courier_name: str | None


class ZoneAssignmentRead(BaseModel):
    """What assigning by zone did: the shipments now on a route, and why the rest stayed."""

    assigned: list[ShipmentRead]
    # In a district no zone has, or in a zone with no courier.
    unmatched: int
    # The zone's courier had no room left.
    full: int


Odometer = Annotated[int, Field(ge=0, le=9_999_999)]


class ShiftStart(BaseModel):
    """A courier starts their day; the odometer is optional."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    odometer_km: Odometer | None = None


class ShiftEnd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    odometer_km: Odometer | None = None


class ShiftRead(BaseModel):
    """A courier's working day and what it came to. `km` needs both odometer readings; the costs
    need the courier's rates, and per delivery at least one delivery."""

    id: uuid.UUID
    courier_id: int
    courier_name: str
    started_at: datetime
    ended_at: datetime | None
    start_km: int | None
    end_km: int | None
    minutes: int
    km: int | None
    delivered: int
    failed: int
    currency: CurrencyCode
    cost_minor: int | None
    cost_per_delivery_minor: int | None


class PrivacyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retention_days: int | None = Field(ge=1, le=3650)


class PrivacyRead(BaseModel):
    """How long recipients' details are kept after a delivery, and how many could go now."""

    retention_days: int | None
    erasable_now: int


class ErasureRead(BaseModel):
    erased: int


class WebhookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: Annotated[str, _text(500)]


class WebhookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    secret: str
    is_active: bool
    created_at: datetime
    last_attempt_at: datetime | None
    last_status: int | None
    last_error: str | None


class WebhookTestRead(BaseModel):
    """How a test call went: the store's answer, or why nothing answered."""

    status: int | None
    error: str | None


class ShipmentImport(BaseModel):
    """Several shipments at once, as an online store exports its orders: all or none are made."""

    model_config = ConfigDict(extra="forbid")

    shipments: Annotated[list[ShipmentCreate], Field(min_length=1, max_length=500)]
