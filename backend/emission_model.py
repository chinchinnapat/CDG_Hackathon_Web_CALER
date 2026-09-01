"""
emission_model.py
------------------
Pure business logic for CO2 estimation. Deliberately has ZERO dependency
on Streamlit, OpenCV, or the UI layer — it's fully unit-testable in
isolation and reusable if you ever swap the frontend.
"""

from dataclasses import dataclass
from typing import Dict, List

from config import EMISSION


@dataclass
class VehicleEmissionState:
    vehicle_id: int
    vehicle_type: str
    total_distance_km: float = 0.0
    total_idle_seconds: float = 0.0
    total_co2_g: float = 0.0
    last_speed_kmh: float = 0.0
    is_idling: bool = False
    first_seen: float = 0.0
    last_seen: float = 0.0


class EmissionCalculator:

    def __init__(self, factors: Dict[str, Dict[str, float]] = None,
                 idle_threshold_kmh: float = None):
        self.factors = factors or EMISSION.factors
        self.idle_threshold_kmh = idle_threshold_kmh or EMISSION.idle_speed_threshold_kmh
        self.vehicles: Dict[int, VehicleEmissionState] = {}

    def _get_or_create(self, vehicle_id: int, vehicle_type: str, now: float) -> VehicleEmissionState:
        if vehicle_id not in self.vehicles:
            self.vehicles[vehicle_id] = VehicleEmissionState(
                vehicle_id=vehicle_id, vehicle_type=vehicle_type,
                first_seen=now, last_seen=now,
            )
        return self.vehicles[vehicle_id]

    def update(self, vehicle_id: int, vehicle_type: str, speed_kmh: float,
               dt_seconds: float, now: float) -> float:
        state = self._get_or_create(vehicle_id, vehicle_type, now)
        factor = self.factors.get(vehicle_type, self.factors["car"])

        state.last_speed_kmh = speed_kmh
        state.last_seen = now

        if speed_kmh < self.idle_threshold_kmh:
            state.is_idling = True
            co2_step = factor["idle_g_per_min"] * (dt_seconds / 60.0)
            state.total_idle_seconds += dt_seconds
        else:
            state.is_idling = False
            distance_km = speed_kmh * (dt_seconds / 3600.0)
            co2_step = factor["moving_g_per_km"] * distance_km
            state.total_distance_km += distance_km

        state.total_co2_g += co2_step
        return co2_step

    def totals_by_type(self) -> Dict[str, float]:
        totals = {v: 0.0 for v in self.factors.keys()}
        for state in self.vehicles.values():
            totals[state.vehicle_type] = totals.get(state.vehicle_type, 0.0) + state.total_co2_g
        return totals

    def grand_total_g(self) -> float:
        return sum(s.total_co2_g for s in self.vehicles.values())

    def idling_count(self) -> int:
        return sum(1 for s in self.vehicles.values() if s.is_idling)

    def vehicle_count_by_type(self) -> Dict[str, int]:
        counts = {v: 0 for v in self.factors.keys()}
        for state in self.vehicles.values():
            counts[state.vehicle_type] = counts.get(state.vehicle_type, 0) + 1
        return counts

    def prune_stale(self, now: float, max_age_seconds: float) -> List[int]:
        stale_ids = [vid for vid, s in self.vehicles.items() if now - s.last_seen > max_age_seconds]
        for vid in stale_ids:
            del self.vehicles[vid]
        return stale_ids
