"""Redes viárias. A grade e a rede real (OSM) implementam a mesma interface (base.py)."""

from urbansim.world.network.grid import GridNetwork, Location


def make_network(cfg):
    """A rede do cenário: a grade, ou a versão da rede real que o cenário aponta (PLANO §14)."""
    if getattr(cfg, "road_version", None) is not None:
        from urbansim.world.network.road import load_road_network

        return load_road_network(
            cfg.road_place,
            cfg.road_version,
            cfg.road_speed_factor,
            getattr(cfg, "road_friction", None),
            getattr(cfg, "road_friction_period", None),
        )
    return GridNetwork(cfg.grid_size, cfg.cell_km, cfg.speed_kmh)


__all__ = ["GridNetwork", "Location", "make_network"]
