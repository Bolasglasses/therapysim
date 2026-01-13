from engine import SimulationEngine, Phase

def run(weeks=5, max_steps=500):
    engine = SimulationEngine()

    steps = 0
    last_week = engine.week

    while steps < max_steps and engine.week <= weeks:
        events = engine.step()
        steps += 1

        for e in events:
            etype = e["type"]

            if etype == "SESSION":
                d = e["data"]
                print(
                    f"Week {d['week']} | "
                    f"Client {d['client_id']} | "
                    f"Acuity {d['acuity_before']} → {d['acuity_after']} | "
                    f"Plateau {d['plateau']}"
                )

            elif etype == "PLATEAU_AVAILABLE":
                d = e["data"]
                print(
                    f"⚠️ PLATEAU | Client {d['client_id']} | "
                    f"Options: {d['options']}"
                )

                # 🔧 TEMP: auto-resolve so the sim continues
                engine.resolve_plateau_decision(
                    client_id=d["client_id"],
                    action="train"
                )

            elif etype == "WEEK_END":
                d = e["data"]
                print(
                    f"\n=== WEEK {d['week']} END ===\n"
                    f"Burnout: {d['burnout']} | "
                    f"Cash: {d['cash']} | "
                    f"XP: {d['xp']} | "
                    f"Clients: {d['clients']}\n"
                )

        # Handle intake automatically for now
        if engine.phase == Phase.INTAKE:
            engine.resolve_intake_and_advance()

    print("\nSimulation finished.")

if __name__ == "__main__":
    run(weeks=8)
