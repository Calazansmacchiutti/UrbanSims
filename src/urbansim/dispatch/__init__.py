from urbansim.dispatch.base import Assignment, DispatchPolicy
from urbansim.dispatch.batch import BatchHungarianPolicy
from urbansim.dispatch.nearest import NearestVehiclePolicy

POLICIES: dict[str, type[DispatchPolicy]] = {
    "nearest": NearestVehiclePolicy,
    "batch": BatchHungarianPolicy,
}

__all__ = ["POLICIES", "Assignment", "BatchHungarianPolicy", "DispatchPolicy", "NearestVehiclePolicy"]
