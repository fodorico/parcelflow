"""Order a courier's stops so the route is short and each one falls inside its time window.

PyVRP (MIT) solves it as a vehicle routing problem with time windows for a single vehicle. The
route is open: it starts where the courier is (or at whichever stop suits best when that's
unknown) and ends at the last stop, with no trip back. Distances are straight lines over the
Earth, so they understate the streets a little, the same for every order compared.
"""

import itertools
import math
from dataclasses import dataclass
from datetime import time

from pyvrp import Model
from pyvrp.stop import MaxRuntime, MultipleCriteria, NoImprovement

# A courier in the city, between traffic and parking: about 20 km/h door to door.
SPEED_M_PER_S = 20_000 / 3600
# Handing over a package, with the PIN and the proof.
SERVICE_S = 5 * 60
# Enough for a day's route of a few dozen stops; it usually stops earlier, once nothing improves.
MAX_RUNTIME_S = 1.0
NO_IMPROVEMENT_ITERATIONS = 2_000
EARTH_RADIUS_M = 6_371_000


@dataclass(frozen=True)
class Point:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Stop:
    key: str
    point: Point
    window_start: time
    window_end: time


def meters(a: Point, b: Point) -> int:
    """Great-circle distance, rounded to the meter."""
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    dlat = lat2 - lat1
    dlon = math.radians(b.longitude - a.longitude)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return round(2 * EARTH_RADIUS_M * math.asin(math.sqrt(h)))


def length(order: list[Stop], start: Point | None) -> int:
    """Meters driven going through the stops in this order, from `start` if given."""
    points = ([start] if start else []) + [stop.point for stop in order]
    return sum(meters(a, b) for a, b in itertools.pairwise(points))


def _seconds(t: time) -> int:
    return t.hour * 3600 + t.minute * 60 + t.second


def optimize(stops: list[Stop], start: Point | None) -> list[Stop]:
    """The stops in the order to visit them. With fewer than two there's nothing to choose."""
    if len(stops) < 2:
        return list(stops)
    model = Model()
    # The courier's position, or a point at no distance from any stop when it's unknown.
    depot_location = model.add_location(
        x=start.longitude if start else 0, y=start.latitude if start else 0
    )
    depot = model.add_depot(depot_location)
    model.add_vehicle_type(num_available=1, start_depot=depot, end_depot=depot)
    locations = []
    for stop in stops:
        location = model.add_location(x=stop.point.longitude, y=stop.point.latitude)
        locations.append(location)
        model.add_client(
            location,
            service_duration=SERVICE_S,
            tw_early=_seconds(stop.window_start),
            tw_late=_seconds(stop.window_end),
        )
    for i, a in enumerate(stops):
        for j, b in enumerate(stops):
            if i != j:
                distance = meters(a.point, b.point)
                model.add_edge(
                    locations[i],
                    locations[j],
                    distance=distance,
                    duration=round(distance / SPEED_M_PER_S),
                )
        out = meters(start, a.point) if start else 0
        model.add_edge(
            depot_location, locations[i], distance=out, duration=round(out / SPEED_M_PER_S)
        )
        # Open route: going back costs nothing.
        model.add_edge(locations[i], depot_location, distance=0, duration=0)
    result = model.solve(
        stop=MultipleCriteria(
            [MaxRuntime(MAX_RUNTIME_S), NoImprovement(NO_IMPROVEMENT_ITERATIONS)]
        ),
        seed=0,
        display=False,
    )
    routes = result.best.routes()
    visited = [activity.idx for activity in routes[0] if activity.is_client()] if routes else []
    order = [stops[i] for i in visited]
    # The solver visits every client (all are required); this keeps any it left out, just in case.
    seen = set(visited)
    return order + [stop for i, stop in enumerate(stops) if i not in seen]
