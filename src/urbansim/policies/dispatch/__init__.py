from urbansim.policies.dispatch.base import Assignment, DispatchPolicy
from urbansim.policies.dispatch.batch import BatchHungarianPolicy
from urbansim.policies.dispatch.nearest import NearestVehiclePolicy

POLICIES: dict[str, type[DispatchPolicy]] = {
    "nearest": NearestVehiclePolicy,
    "batch": BatchHungarianPolicy,
}

__all__ = ["POLICIES", "Assignment", "BatchHungarianPolicy", "DispatchPolicy", "NearestVehiclePolicy"]
