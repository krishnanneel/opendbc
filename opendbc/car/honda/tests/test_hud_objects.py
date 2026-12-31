import unittest

from opendbc.can import CANPacker, CANParser
from opendbc.car.honda.hud_objects import CAR_TYPE_CAR, CAR_TYPE_TRUCK, SLOT_TIMEOUT_NS, HudObjectTracker, create_hud_object

DBC = "honda_bosch_radarless_generated"
BUS = 2
T0 = 1_000_000_000


class TestHudObjectTracker(unittest.TestCase):
  def setUp(self):
    self.packer = CANPacker(DBC)
    self.parser = CANParser(DBC, [("HUD_OBJECTS", float("nan"))], BUS)
    self.tracker = HudObjectTracker()

  def send(self, mux, t, **kw):
    track = {"d_rel": 40.0, "y_rel": -3.5, "object_id": 5, "is_lead_car": 0, "car_type": CAR_TYPE_TRUCK, "rotation": 0, **kw}
    self.parser.update([(t, [create_hud_object(self.packer, BUS, mux, track)])])
    self.tracker.update(self.parser)

  def idle(self, t):
    self.parser.update([(t, [])])
    self.tracker.update(self.parser)

  def test_truck_decodes_on_the_right(self):
    self.send(2, T0)
    obj = self.tracker.snapshot()[1]
    assert obj.valid and obj.is_truck and obj.car_type == -7
    assert obj.object_id == 5
    assert abs(obj.d_rel - 40.0) < 0.21
    assert abs(obj.y_rel + 3.5) < 1e-6  # negative = right of the car

  def test_car_is_not_a_truck(self):
    self.send(2, T0, car_type=CAR_TYPE_CAR, y_rel=3.5)
    obj = self.tracker.snapshot()[1]
    assert obj.valid and not obj.is_truck and obj.y_rel > 0

  def test_every_mux_bank_refreshes_the_same_slot(self):
    for i, mux in enumerate((2, 18, 34, 50)):
      self.send(mux, T0 + i, d_rel=50.0 - 10 * i)
      assert self.tracker.snapshot()[1].ts_nanos == T0 + i

  def test_slot_goes_stale_when_the_camera_stops(self):
    self.send(2, T0)
    self.idle(T0 + SLOT_TIMEOUT_NS)
    assert self.tracker.snapshot()[1].fresh(T0 + SLOT_TIMEOUT_NS)
    self.idle(T0 + SLOT_TIMEOUT_NS + 1)
    obj = self.tracker.snapshot()[1]
    assert obj.valid  # the last value is kept ...
    assert not obj.fresh(T0 + SLOT_TIMEOUT_NS + 1)  # ... but it no longer counts

  def test_other_slots_do_not_refresh_this_one(self):
    self.send(2, T0)
    self.send(3, T0 + SLOT_TIMEOUT_NS + 1)
    slots = self.tracker.snapshot()
    assert not slots[1].fresh(T0 + SLOT_TIMEOUT_NS + 1)
    assert slots[2].fresh(T0 + SLOT_TIMEOUT_NS + 1)

  def test_empty_slot_and_never_seen_are_not_fresh(self):
    assert not any(o.fresh(0) or o.fresh(T0) for o in self.tracker.snapshot())
    self.send(2, T0)
    self.parser.update([(T0 + 1, [create_hud_object(self.packer, BUS, 18, None)])])
    self.tracker.update(self.parser)
    assert not self.tracker.snapshot()[1].fresh(T0 + 1)


if __name__ == "__main__":
  unittest.main()
