
"""
emission_model.py
-----------------

Business logic for estimating CO2 emissions.

Supported vehicle types:
    ICE
    HEV
    EV
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from config import EMISSION


# ============================================================
# VEHICLE STATE
# ============================================================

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


# ============================================================
# EMISSION CALCULATOR
# ============================================================

class EmissionCalculator:

    def __init__(
        self,
        factors: Optional[
            Dict[str, Dict[str, float]]
        ] = None,
        idle_threshold_kmh: Optional[float] = None,
    ):

        # ใช้ emission factors จาก config
        self.factors = (
            factors
            if factors is not None
            else EMISSION.factors
        )

        # ใช้ idle threshold จาก config
        self.idle_threshold_kmh = (
            idle_threshold_kmh
            if idle_threshold_kmh is not None
            else EMISSION.idle_speed_threshold_kmh
        )

        # เก็บรถทั้งหมดที่กำลัง track
        self.vehicles: Dict[
            int,
            VehicleEmissionState
        ] = {}

    # ========================================================
    # GET / CREATE VEHICLE
    # ========================================================

    def _get_or_create(
        self,
        vehicle_id: int,
        vehicle_type: str,
        now: float,
    ) -> VehicleEmissionState:

        # ----------------------------------------------------
        # ตรวจสอบว่า class ที่ส่งมาอยู่ใน config หรือไม่
        # ----------------------------------------------------

        if vehicle_type not in self.factors:

            raise ValueError(
                f"Unknown vehicle type: {vehicle_type}"
            )

        # ----------------------------------------------------
        # ถ้ายังไม่มีรถ ID นี้
        # ให้สร้าง state ใหม่
        # ----------------------------------------------------

        if vehicle_id not in self.vehicles:

            self.vehicles[vehicle_id] = (
                VehicleEmissionState(
                    vehicle_id=vehicle_id,
                    vehicle_type=vehicle_type,
                    first_seen=now,
                    last_seen=now,
                )
            )

        state = self.vehicles[vehicle_id]

        # ----------------------------------------------------
        # อัปเดตประเภทของรถ
        # ----------------------------------------------------

        state.vehicle_type = vehicle_type

        return state

    # ========================================================
    # UPDATE
    # ========================================================

    def update(
        self,
        vehicle_id: int,
        vehicle_type: str,
        speed_kmh: float,
        dt_seconds: float,
        now: float,
    ) -> float:

        # ----------------------------------------------------
        # ป้องกัน dt ผิดปกติ
        # ----------------------------------------------------

        dt_seconds = max(
            0.0,
            min(
                float(dt_seconds),
                2.0,
            ),
        )

        # ----------------------------------------------------
        # ป้องกัน speed ติดลบ
        # ----------------------------------------------------

        speed_kmh = max(
            0.0,
            float(speed_kmh),
        )

        # ----------------------------------------------------
        # Get vehicle
        # ----------------------------------------------------

        state = self._get_or_create(
            vehicle_id,
            vehicle_type,
            now,
        )

        # ----------------------------------------------------
        # Get emission factor
        # ----------------------------------------------------

        factor = self.factors[
            state.vehicle_type
        ]

        # ----------------------------------------------------
        # Update state
        # ----------------------------------------------------

        state.last_speed_kmh = speed_kmh

        state.last_seen = now

        # ====================================================
        # IDLING
        # ====================================================

        if speed_kmh < self.idle_threshold_kmh:

            state.is_idling = True

            co2_step = (
                factor["idle_g_per_min"]
                * dt_seconds
                / 60.0
            )

            state.total_idle_seconds += (
                dt_seconds
            )

        # ====================================================
        # MOVING
        # ====================================================

        else:

            state.is_idling = False

            # speed km/h
            # dt seconds
            # => distance km

            distance_km = (
                speed_kmh
                * dt_seconds
                / 3600.0
            )

            co2_step = (
                factor["moving_g_per_km"]
                * distance_km
            )

            state.total_distance_km += (
                distance_km
            )

        # ====================================================
        # TOTAL CO2
        # ====================================================

        state.total_co2_g += co2_step

        return co2_step

    # ========================================================
    # TOTAL CO2
    # ========================================================

    def grand_total_g(self) -> float:

        return sum(
            state.total_co2_g
            for state in self.vehicles.values()
        )

    # ========================================================
    # CO2 BY TYPE
    # ========================================================

    def totals_by_type(
        self,
    ) -> Dict[str, float]:

        totals = {
            vehicle_type: 0.0
            for vehicle_type in self.factors
        }

        for state in self.vehicles.values():

            totals[state.vehicle_type] = (
                totals.get(
                    state.vehicle_type,
                    0.0,
                )
                + state.total_co2_g
            )

        return totals

    # ========================================================
    # VEHICLE COUNT BY TYPE
    # ========================================================

    def vehicle_count_by_type(
        self,
    ) -> Dict[str, int]:

        counts = {
            vehicle_type: 0
            for vehicle_type in self.factors
        }

        for state in self.vehicles.values():

            counts[state.vehicle_type] = (
                counts.get(
                    state.vehicle_type,
                    0,
                )
                + 1
            )

        return counts

    # ========================================================
    # IDLING COUNT
    # ========================================================

    def idling_count(self) -> int:

        return sum(
            1
            for state in self.vehicles.values()
            if state.is_idling
        )

    # ========================================================
    # ACTIVE VEHICLE COUNT
    # ========================================================

    def active_vehicle_count(self) -> int:

        return len(self.vehicles)

    # ========================================================
    # GET VEHICLE
    # ========================================================

    def get_vehicle(
        self,
        vehicle_id: int,
    ) -> Optional[VehicleEmissionState]:

        return self.vehicles.get(
            vehicle_id
        )

    # ========================================================
    # REMOVE STALE VEHICLES
    # ========================================================

    def prune_stale(
        self,
        now: float,
        max_age_seconds: float,
    ) -> List[int]:

        stale_ids = [

            vehicle_id

            for vehicle_id, state
            in self.vehicles.items()

            if (
                now
                - state.last_seen
                > max_age_seconds
            )
        ]

        for vehicle_id in stale_ids:

            del self.vehicles[
                vehicle_id
            ]

        return stale_ids

    # ========================================================
    # RESET
    # ========================================================

    def reset(self):

        self.vehicles.clear()

