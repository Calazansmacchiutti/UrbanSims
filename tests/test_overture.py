"""§24.2: a tabela de categorias do Overture, a contagem por raio e a razão de completude."""

import numpy as np
import pandas as pd

from urbansim.world import overture as O


def test_classify_follows_table_and_filters():
    df = pd.DataFrame({
        "h0": ["shopping", "food_and_drink", "services_and_business", "services_and_business",
               "lifestyle_services", "real_estate_service", "shopping", "shopping", "education"],
        "h1": ["market", "restaurant", "legal_service", "home_service", "personal_or_beauty_service",
               "financial_service", "kiosk", "kiosk", None],
        "confidence": [0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.3, 0.9, 0.9],
        "operating_status": ["open", None, "open", "open", "open", "open", "open", "permanently_closed", "open"],
    })
    c = O.classify(df)
    assert c["comercio"].tolist() == [True, False, False, False, True, False, False, False, False]
    assert c["alimentacao"].tolist() == [False, True, False, False, False, False, False, False, False]
    assert c["escritorio"].tolist() == [False, False, True, False, False, True, False, False, False]


def test_counts_near_and_completeness():
    nodes = np.array([[0.0, 0.0], [10.0, 0.0]])
    pts = np.array([[0.1, 0.0], [0.0, 0.2], [0.3, 0.0], [10.0, 0.05]])
    assert O.counts_near(nodes, pts).tolist() == [2, 1]
    assert O.counts_near(nodes, np.zeros((0, 2))).tolist() == [0, 0]
    r = O.completeness(np.array([5, 10, 1, 100]), np.array([10, 20, 2, 200]), min_ovt=10)
    assert r == {"k": 0.5, "n_nodes": 3}
