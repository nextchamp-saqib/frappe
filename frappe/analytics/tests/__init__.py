import json


def metric_doc(name: str, spec: dict, **fields) -> dict:
	"""A Metric document's values: its name, the metric it stores (a spec's metric, without its
	version) and its other fields."""
	return {"doctype": "Metric", "metric_name": name, "spec": json.dumps({"version": 1, **spec}), **fields}
