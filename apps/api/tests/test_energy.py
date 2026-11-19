from asaru.core.energy import co2e_from_wh, gpu_energy_wh


def test_gpu_energy_uses_only_power_above_idle():
    # 10 W idle, then 30 W and 40 W for one second each: (20 + 30) / 3600 Wh.
    assert gpu_energy_wh([30.0, 40.0], idle_w=10.0, interval_s=1.0) == round(50 / 3600, 6)


def test_gpu_energy_never_turns_below_idle_power_into_negative_energy():
    assert gpu_energy_wh([5.0, 10.0], idle_w=10.0, interval_s=1.0) == 0.0


def test_converts_measured_energy_to_tunisian_carbon_impact():
    # 1 kWh on the 2025 Tunisian average grid is 560 gCO2e.
    assert co2e_from_wh(1000.0) == 560.0
