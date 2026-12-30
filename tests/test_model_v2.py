import unittest

from sklearn.tree import DecisionTreeClassifier

from compare_v2 import predict_rules, tree_rules


class Rules(unittest.TestCase):
    def test_export_round_trip(self):
        samples = [[i, 0, 0] for i in range(12)]
        for labels in [[3 <= i < 8 for i in range(12)], [False] * 12, [True] * 12]:
            model = DecisionTreeClassifier(random_state=42, max_depth=2).fit(
                samples, labels
            )
            exported = tree_rules(model)
            probe = samples + [[2.5, 0, 0], [7.50000001, 0, 0]]
            self.assertEqual(
                [predict_rules(exported, v) for v in probe],
                model.predict(probe).tolist(),
            )
