"""Physics-based engine model for realistic simulation.

This module provides a physics engine that models realistic engine
behavior including RPM response to throttle, temperature changes,
oil pressure relationships, and vehicle speed calculations.

Example:
    Using the physics engine with the simulator::

        from haltech_mock import HaltechSimulator
        from haltech_mock.physics import PhysicsEngine

        sim = HaltechSimulator(interface=interface)
        physics = PhysicsEngine(sim)

        # Apply throttle and let physics update
        physics.set_throttle(0.75)  # 75% throttle
        physics.update(dt=0.02)  # 20ms time step
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from haltech_mock.simulator import HaltechSimulator


@dataclass
class EngineConfig:
    """Configuration for engine physics parameters.

    Attributes:
        idle_rpm: Engine idle RPM.
        redline_rpm: Maximum safe RPM (redline).
        rev_limit_rpm: Hard rev limit.
        peak_torque_rpm: RPM at which peak torque occurs.
        inertia: Rotational inertia coefficient (affects acceleration).
        friction: Internal friction coefficient (affects deceleration).
        throttle_response: How quickly throttle affects torque (0-1).
        coolant_thermal_mass: How slowly coolant temperature changes.
        oil_thermal_mass: How slowly oil temperature changes.
        ambient_temp_k: Ambient temperature in Kelvin.
        thermostat_temp_k: Thermostat opening temperature in Kelvin.

    Example:
        >>> config = EngineConfig(idle_rpm=900, redline_rpm=7500)
    """

    idle_rpm: float = 850.0
    redline_rpm: float = 7000.0
    rev_limit_rpm: float = 7500.0
    peak_torque_rpm: float = 4500.0
    inertia: float = 0.15
    friction: float = 0.02
    throttle_response: float = 0.8
    coolant_thermal_mass: float = 100.0
    oil_thermal_mass: float = 50.0
    ambient_temp_k: float = 298.15  # 25°C
    thermostat_temp_k: float = 355.15  # 82°C


@dataclass
class TransmissionConfig:
    """Configuration for transmission and drivetrain.

    Attributes:
        gear_ratios: List of gear ratios (index 0 is neutral).
        final_drive: Final drive ratio.
        tire_diameter_m: Tire diameter in meters.
        shift_time: Time to complete a gear shift in seconds.

    Example:
        >>> trans = TransmissionConfig(
        ...     gear_ratios=[0, 3.5, 2.2, 1.5, 1.1, 0.9, 0.75],
        ...     final_drive=3.7,
        ... )
    """

    gear_ratios: list[float] = field(default_factory=lambda: [0.0, 3.5, 2.2, 1.5, 1.1, 0.9, 0.75])
    final_drive: float = 3.7
    tire_diameter_m: float = 0.635  # ~25" tire
    shift_time: float = 0.15


@dataclass
class VehicleConfig:
    """Configuration for vehicle physics.

    Attributes:
        mass_kg: Vehicle mass in kg.
        drag_coefficient: Aerodynamic drag coefficient.
        frontal_area_m2: Frontal area in square meters.
        rolling_resistance: Tire rolling resistance coefficient.

    Example:
        >>> vehicle = VehicleConfig(mass_kg=1400, drag_coefficient=0.32)
    """

    mass_kg: float = 1400.0
    drag_coefficient: float = 0.35
    frontal_area_m2: float = 2.0
    rolling_resistance: float = 0.015


class PhysicsEngine:
    """Physics-based engine simulation.

    Models realistic engine, transmission, and vehicle physics for
    generating authentic CAN bus data. Tracks state over time and
    updates the simulator's engine state accordingly.

    Attributes:
        simulator: The HaltechSimulator being controlled.
        engine_config: Engine physics parameters.
        trans_config: Transmission configuration.
        vehicle_config: Vehicle physics parameters.

    Example:
        >>> physics = PhysicsEngine(simulator)
        >>> physics.set_throttle(0.5)
        >>> physics.set_gear(3)
        >>> for _ in range(100):
        ...     physics.update(0.02)  # 50Hz update rate
    """

    def __init__(
        self,
        simulator: HaltechSimulator,
        *,
        engine_config: EngineConfig | None = None,
        trans_config: TransmissionConfig | None = None,
        vehicle_config: VehicleConfig | None = None,
    ) -> None:
        """Initialize the physics engine.

        Args:
            simulator: The HaltechSimulator to update.
            engine_config: Engine physics parameters.
            trans_config: Transmission configuration.
            vehicle_config: Vehicle physics parameters.
        """
        self._simulator = simulator
        self._engine = engine_config or EngineConfig()
        self._trans = trans_config or TransmissionConfig()
        self._vehicle = vehicle_config or VehicleConfig()

        # Internal physics state
        self._throttle: float = 0.0
        self._gear: int = 0  # 0 = neutral
        self._clutch_engaged: bool = True
        self._rpm: float = self._engine.idle_rpm
        self._speed_mps: float = 0.0  # m/s
        self._coolant_temp_k: float = self._engine.ambient_temp_k
        self._oil_temp_k: float = self._engine.ambient_temp_k
        self._running: bool = True
        self._warmup_time: float = 0.0

    @property
    def throttle(self) -> float:
        """Get current throttle position (0-1)."""
        return self._throttle

    @property
    def gear(self) -> int:
        """Get current gear (0 = neutral)."""
        return self._gear

    @property
    def rpm(self) -> float:
        """Get current engine RPM."""
        return self._rpm

    @property
    def speed_kmh(self) -> float:
        """Get current vehicle speed in km/h."""
        return self._speed_mps * 3.6

    @property
    def coolant_temp_k(self) -> float:
        """Get current coolant temperature in Kelvin."""
        return self._coolant_temp_k

    @property
    def oil_temp_k(self) -> float:
        """Get current oil temperature in Kelvin."""
        return self._oil_temp_k

    def set_throttle(self, position: float) -> None:
        """Set throttle position.

        Args:
            position: Throttle position from 0.0 (closed) to 1.0 (WOT).
        """
        self._throttle = max(0.0, min(1.0, position))

    def set_gear(self, gear: int) -> None:
        """Set current gear.

        Args:
            gear: Gear number (0 = neutral, 1 = first, etc.).
        """
        max_gear = len(self._trans.gear_ratios) - 1
        self._gear = max(0, min(max_gear, gear))

    def set_clutch(self, engaged: bool) -> None:
        """Set clutch state.

        Args:
            engaged: True if clutch is engaged (connected).
        """
        self._clutch_engaged = engaged

    def start_engine(self) -> None:
        """Start the engine."""
        self._running = True
        self._rpm = self._engine.idle_rpm

    def stop_engine(self) -> None:
        """Stop the engine."""
        self._running = False
        self._rpm = 0.0

    def update(self, dt: float) -> None:
        """Update physics simulation for one time step.

        Calculates new RPM, temperatures, pressures, and vehicle speed
        based on current inputs and physics model.

        Args:
            dt: Time step in seconds.
        """
        if not self._running:
            self._update_stopped(dt)
            return

        self._warmup_time += dt
        self._update_rpm(dt)
        self._update_temperatures(dt)
        self._update_vehicle_speed(dt)
        self._sync_to_simulator()

    def _update_stopped(self, dt: float) -> None:
        """Update state when engine is stopped.

        Args:
            dt: Time step in seconds.
        """
        # Cool down towards ambient
        cool_rate = 0.01  # Kelvin per second
        self._coolant_temp_k += (
            (self._engine.ambient_temp_k - self._coolant_temp_k) * cool_rate * dt
        )
        self._oil_temp_k += (self._engine.ambient_temp_k - self._oil_temp_k) * cool_rate * dt
        self._sync_to_simulator()

    def _update_rpm(self, dt: float) -> None:
        """Update engine RPM based on throttle and load.

        Args:
            dt: Time step in seconds.
        """
        # Calculate target RPM based on throttle
        throttle_rpm_range = self._engine.redline_rpm - self._engine.idle_rpm
        target_rpm = self._engine.idle_rpm + self._throttle * throttle_rpm_range

        # If in gear and clutch engaged, RPM is tied to wheel speed
        if self._gear > 0 and self._clutch_engaged:
            wheel_rpm = self._calculate_wheel_rpm()
            gear_ratio = self._trans.gear_ratios[self._gear]
            engine_rpm_from_wheels = wheel_rpm * gear_ratio * self._trans.final_drive

            # Blend between wheel-driven and throttle-driven RPM
            load_factor = min(1.0, self._speed_mps / 10.0)  # More load at higher speeds
            target_rpm = target_rpm * (1 - load_factor) + engine_rpm_from_wheels * load_factor

        # Apply inertia to RPM change
        rpm_diff = target_rpm - self._rpm
        response = self._engine.throttle_response / self._engine.inertia
        self._rpm += rpm_diff * response * dt

        # Apply friction/engine braking
        friction_torque = self._engine.friction * self._rpm
        self._rpm -= friction_torque * dt

        # Apply idle control
        if self._throttle < 0.05 and self._rpm < self._engine.idle_rpm:
            idle_correction = (self._engine.idle_rpm - self._rpm) * 2.0
            self._rpm += idle_correction * dt

        # Clamp RPM
        self._rpm = max(0.0, min(self._engine.rev_limit_rpm, self._rpm))

    def _update_temperatures(self, dt: float) -> None:
        """Update coolant and oil temperatures.

        Args:
            dt: Time step in seconds.
        """
        # Calculate heat generation based on RPM and load
        load = self._throttle * (self._rpm / self._engine.redline_rpm)
        heat_generation = load * 50.0  # Kelvin per second at full load

        # Coolant temperature
        coolant_heat_in = heat_generation / self._engine.coolant_thermal_mass
        coolant_heat_out = (self._coolant_temp_k - self._engine.ambient_temp_k) * 0.02

        # Thermostat effect - cooling kicks in above thermostat temp
        if self._coolant_temp_k > self._engine.thermostat_temp_k:
            cooling_factor = min(
                1.0, (self._coolant_temp_k - self._engine.thermostat_temp_k) / 20.0
            )
            coolant_heat_out *= 1.0 + cooling_factor * 3.0

        self._coolant_temp_k += (coolant_heat_in - coolant_heat_out) * dt

        # Oil temperature (follows coolant but slower, runs hotter)
        oil_heat_in = heat_generation / self._engine.oil_thermal_mass
        oil_heat_out = (self._oil_temp_k - self._coolant_temp_k) * 0.01
        self._oil_temp_k += (oil_heat_in - oil_heat_out) * dt

        # Clamp temperatures
        self._coolant_temp_k = max(self._engine.ambient_temp_k, min(400.0, self._coolant_temp_k))
        self._oil_temp_k = max(self._engine.ambient_temp_k, min(420.0, self._oil_temp_k))

    def _update_vehicle_speed(self, dt: float) -> None:
        """Update vehicle speed based on engine power and drag.

        Args:
            dt: Time step in seconds.
        """
        if self._gear == 0 or not self._clutch_engaged:
            # In neutral or clutch out - coast to stop
            drag = self._calculate_drag()
            rolling = self._vehicle.rolling_resistance * self._vehicle.mass_kg * 9.81
            decel = (drag + rolling) / self._vehicle.mass_kg
            self._speed_mps = max(0.0, self._speed_mps - decel * dt)
            return

        # Calculate engine torque (simplified model)
        torque = self._calculate_engine_torque()

        # Apply gear reduction
        gear_ratio = self._trans.gear_ratios[self._gear]
        wheel_torque = torque * gear_ratio * self._trans.final_drive

        # Calculate wheel force
        wheel_radius = self._trans.tire_diameter_m / 2
        wheel_force = wheel_torque / wheel_radius

        # Calculate drag and rolling resistance
        drag = self._calculate_drag()
        rolling = self._vehicle.rolling_resistance * self._vehicle.mass_kg * 9.81

        # Net force
        net_force = wheel_force - drag - rolling

        # Calculate acceleration
        accel = net_force / self._vehicle.mass_kg

        # Update speed
        self._speed_mps += accel * dt
        self._speed_mps = max(0.0, self._speed_mps)

    def _calculate_engine_torque(self) -> float:
        """Calculate current engine torque.

        Returns:
            Engine torque in Nm.
        """
        # Simplified torque curve
        max_torque = 400.0  # Nm
        rpm_factor = 1.0 - abs(self._rpm - self._engine.peak_torque_rpm) / self._engine.redline_rpm
        rpm_factor = max(0.3, rpm_factor)

        return max_torque * self._throttle * rpm_factor

    def _calculate_drag(self) -> float:
        """Calculate aerodynamic drag force.

        Returns:
            Drag force in Newtons.
        """
        air_density = 1.225  # kg/m³
        return (
            0.5
            * air_density
            * self._vehicle.drag_coefficient
            * self._vehicle.frontal_area_m2
            * self._speed_mps**2
        )

    def _calculate_wheel_rpm(self) -> float:
        """Calculate wheel RPM from vehicle speed.

        Returns:
            Wheel RPM.
        """
        wheel_circumference = math.pi * self._trans.tire_diameter_m
        wheel_rps = self._speed_mps / wheel_circumference
        return wheel_rps * 60.0

    def _calculate_oil_pressure(self) -> float:
        """Calculate oil pressure based on RPM and temperature.

        Returns:
            Oil pressure in kPa.
        """
        # Base pressure scales with RPM
        base_pressure = 150.0 + (self._rpm / self._engine.redline_rpm) * 350.0

        # Reduce pressure at high oil temps
        temp_factor = 1.0 - max(0, (self._oil_temp_k - 383.15) / 50.0) * 0.2

        return base_pressure * temp_factor

    def _calculate_manifold_pressure(self) -> float:
        """Calculate manifold pressure based on throttle.

        Returns:
            Manifold pressure in kPa.
        """
        # Atmospheric is ~101.3 kPa
        # Closed throttle = vacuum (~30 kPa)
        # WOT = atmospheric or boost
        vacuum = 101.3 - 70.0 * (1.0 - self._throttle)
        return max(30.0, vacuum)

    def _calculate_lambda(self) -> float:
        """Calculate air-fuel ratio (lambda).

        Returns:
            Lambda value (1.0 = stoichiometric).
        """
        # Slightly rich under load, lean at cruise
        if self._throttle > 0.8:
            return 0.85  # Rich for power
        if self._throttle < 0.2:
            return 1.05  # Lean cruise
        return 1.0  # Stoichiometric

    def _sync_to_simulator(self) -> None:
        """Sync physics state to the simulator."""
        state = self._simulator.state

        # Engine core
        state.rpm = self._rpm
        state.throttle_position = self._throttle * 100.0
        state.engine_demand = self._throttle * 100.0

        # Temperatures
        state.coolant_temp_k = self._coolant_temp_k
        state.oil_temp_k = self._oil_temp_k
        state.air_temp_k = self._engine.ambient_temp_k

        # Pressures
        state.oil_pressure_kpa = self._calculate_oil_pressure()
        state.manifold_pressure_kpa = self._calculate_manifold_pressure()

        # Lambda
        state.wideband_lambda_1 = self._calculate_lambda()
        state.wideband_lambda_2 = self._calculate_lambda()
        state.target_lambda = 1.0 if self._throttle < 0.8 else 0.85

        # Drivetrain
        state.gear = self._gear
        state.vehicle_speed_kmh = self.speed_kmh

        # Wheel speeds (assuming no slip)
        state.wheel_speed_fl_kmh = self.speed_kmh
        state.wheel_speed_fr_kmh = self.speed_kmh
        state.wheel_speed_rl_kmh = self.speed_kmh
        state.wheel_speed_rr_kmh = self.speed_kmh

        # Electrical
        state.battery_voltage = 14.2 if self._running else 12.6

        # Switches
        state.ignition_on = self._running
        state.clutch_switch = not self._clutch_engaged


def create_physics_simulator(
    simulator: HaltechSimulator,
    *,
    performance: str = "street",
) -> PhysicsEngine:
    """Create a physics engine with preset configurations.

    Args:
        simulator: The HaltechSimulator to update.
        performance: Performance preset ("street", "sport", "race").

    Returns:
        Configured PhysicsEngine instance.

    Example:
        >>> physics = create_physics_simulator(sim, performance="sport")
    """
    if performance == "race":
        engine = EngineConfig(
            idle_rpm=1200,
            redline_rpm=9000,
            rev_limit_rpm=9500,
            peak_torque_rpm=6500,
            inertia=0.08,
            friction=0.01,
            throttle_response=0.95,
        )
        trans = TransmissionConfig(
            gear_ratios=[0.0, 2.9, 2.0, 1.5, 1.2, 1.0, 0.85],
            final_drive=4.1,
        )
        vehicle = VehicleConfig(
            mass_kg=1100,
            drag_coefficient=0.30,
            frontal_area_m2=1.8,
        )
    elif performance == "sport":
        engine = EngineConfig(
            idle_rpm=950,
            redline_rpm=8000,
            rev_limit_rpm=8500,
            peak_torque_rpm=5500,
            inertia=0.10,
            friction=0.015,
            throttle_response=0.90,
        )
        trans = TransmissionConfig(
            gear_ratios=[0.0, 3.2, 2.1, 1.5, 1.1, 0.9, 0.75],
            final_drive=3.9,
        )
        vehicle = VehicleConfig(
            mass_kg=1300,
            drag_coefficient=0.32,
            frontal_area_m2=1.9,
        )
    else:  # street
        engine = EngineConfig()
        trans = TransmissionConfig()
        vehicle = VehicleConfig()

    return PhysicsEngine(
        simulator,
        engine_config=engine,
        trans_config=trans,
        vehicle_config=vehicle,
    )
