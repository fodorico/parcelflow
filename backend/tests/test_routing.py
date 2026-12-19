"""The route optimizer, without the database: short routes that keep each stop's window."""

from datetime import time

from app.routing import Point, Stop, length, meters, optimize

ALL_DAY = (time(8), time(20))


def stop(key: str, latitude: float, longitude: float, window: tuple[time, time] = ALL_DAY) -> Stop:
    return Stop(key, Point(latitude, longitude), *window)


# Four corners along Av. Rivadavia, west to east, about a kilometer apart.
WEST = stop("west", -34.6280, -58.4630)
MIDDLE_WEST = stop("middle_west", -34.6200, -58.4520)
MIDDLE_EAST = stop("middle_east", -34.6150, -58.4400)
EAST = stop("east", -34.6090, -58.4290)


def test_meters_between_two_points() -> None:
    # A degree of latitude is 111.2 km on a sphere of the Earth's mean radius.
    assert meters(Point(-34, -58), Point(-35, -58)) == 111_195
    assert meters(Point(0, 0), Point(0, 0)) == 0


def test_stops_along_a_street_are_visited_in_line() -> None:
    shuffled = [MIDDLE_EAST, WEST, EAST, MIDDLE_WEST]
    order = optimize(shuffled, start=Point(-34.6300, -58.4660))
    assert [s.key for s in order] == ["west", "middle_west", "middle_east", "east"]
    assert length(order, Point(-34.6300, -58.4660)) < length(shuffled, Point(-34.6300, -58.4660))


def test_without_a_start_the_route_begins_at_an_end() -> None:
    order = optimize([MIDDLE_EAST, WEST, EAST, MIDDLE_WEST], start=None)
    assert [s.key for s in order] in (
        ["west", "middle_west", "middle_east", "east"],
        ["east", "middle_east", "middle_west", "west"],
    )


def test_an_early_window_comes_first_even_if_it_is_farther() -> None:
    east_early = stop("east", -34.6090, -58.4290, (time(8), time(9)))
    west_late = stop("west", -34.6280, -58.4630, (time(11), time(13)))
    order = optimize([west_late, MIDDLE_WEST, east_early], start=Point(-34.6300, -58.4660))
    assert order[0].key == "east"
    assert order[-1].key == "west"


def test_one_stop_or_none_needs_no_solver() -> None:
    assert optimize([], start=None) == []
    assert optimize([WEST], start=None) == [WEST]
