"""Reproduce review findings with project code and SQLite in-memory only.

Run: python output/nguoi-4-review-2026-11-24/verification/backend_review_checks.py
Assertions describe CURRENT behavior, including defects; these are not tests of
the expected behavior after fixing those defects. No project source is changed.
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT / "backend-thuyet-minh"))

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from core.database import Base, engine as configured_engine
from domain.entities import Poi, Room, Tour, TourPoi
from domain.schemas import PoiCreate, TourCreate, TourUpdate
from services.map_service import MapService


def report(name, **values):
    print(json.dumps({"check": name, **values}, ensure_ascii=False))


def refuse_real_database(*args, **kwargs):
    raise AssertionError("This script must not connect to the configured museum database")


def main():
    event.listen(configured_engine, "do_connect", refuse_real_database)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    with sessions() as db:
        db.add(Room(id="r", code="R", name_vi="Room", name_en="Room"))
        db.add_all([
            Poi(id="p1", code="P1", room_id="r", name_vi="One", name_en="One",
                lat=10.85, lng=106.79, geofence_radius=10),
            Poi(id="p2", code="P2", room_id="r", name_vi="Two", name_en="Two",
                lat=10.861, lng=106.79, geofence_radius=2000),
        ])
        db.commit()

    def fail_second_stop(mapper, connection, target):
        if target.poi_id == "p2":
            raise RuntimeError("Injected second-stop database failure")

    event.listen(TourPoi, "before_insert", fail_second_stop)
    try:
        with sessions() as db:
            try:
                MapService(db).create_tour(TourCreate(
                    title_vi="Partial", title_en="Partial", poi_ids_in_order=["p1", "p2"],
                ))
            except RuntimeError as error:
                assert str(error) == "Injected second-stop database failure"
                db.rollback()
            else:
                raise AssertionError("Expected the injected insert failure")
        with sessions() as db:
            tours, stops = db.query(Tour).count(), db.query(TourPoi).count()
            assert (tours, stops) == (1, 1)
            report("issue_16_partial_creation_confirmed", persisted_tours=tours, persisted_stops=stops)
    finally:
        event.remove(TourPoi, "before_insert", fail_second_stop)

    with sessions() as db:
        service = MapService(db)
        tour_id = db.query(Tour).one().id
        null_result = service.update_tour(tour_id, TourUpdate(poi_ids_in_order=None))
        empty_result = service.update_tour(tour_id, TourUpdate(poi_ids_in_order=[]))
        assert len(null_result.stops) == 1
        assert len(empty_result.stops) == 0
        report("null_vs_empty_confirmed", stops_after_null=len(null_result.stops),
               stops_after_empty=len(empty_result.stops))

        payload = PoiCreate(code="X", room_id="r", name_vi="X", name_en="X",
                            lat=10.861, lng=106.79, geofence_radius=2000)
        distance = service._haversine_meters(10.85, 106.79, 10.861, 106.79)
        candidate_ids = {poi.id for poi in service.pois.find_nearby(10.85, 106.79)}
        assert distance < payload.geofence_radius
        assert "p2" not in candidate_ids
        report("bounding_box_false_negative_confirmed", distance_m=round(distance, 2),
               radius_m=payload.geofence_radius, p2_returned_as_candidate=False)

        for index in range(60):
            db.add(Tour(id=f"t{index}", title_vi=f"T{index}", title_en=f"T{index}"))
        db.commit()
        total = db.query(Tour).count()
        visitor_count = len(service.list_tours())
        admin_count = len(service.list_tours_for_admin())
        assert (total, visitor_count, admin_count) == (61, 50, 50)
        report("silent_50_tour_limit_confirmed", persisted_tours=total,
               visitor_list_count=visitor_count, admin_list_count=admin_count)
    engine.dispose()
    event.remove(configured_engine, "do_connect", refuse_real_database)


if __name__ == "__main__":
    main()
