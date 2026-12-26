"""Offline Run 14 tooling. Source: NYC Taxi and Limousine Commission (TLC) Trip Record Data."""

DE = tuple(f"{s}{i}" for s in "ST" for i in range(1, 5))
REASONS = DE + ("C1", "C2", "C3", "C4", "CLEAN", "FORMAT")
