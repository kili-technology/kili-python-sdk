def mocked__project_assets(where, *_):
    project_id = where.project_id
    if project_id in ["object_detection", "project_id"]:
        job_object_detection = {
            "JOB_0": {
                "annotations": [
                    {
                        "categories": [{"confidence": 100, "name": "OBJECT_A"}],
                        "jobName": "JOB_0",
                        "mid": "2022040515434712-7532",
                        "mlTask": "OBJECT_DETECTION",
                        "boundingPoly": [
                            {
                                "normalizedVertices": [
                                    {"x": 0.16504140348233334, "y": 0.7986938935103378},
                                    {"x": 0.16504140348233334, "y": 0.2605618833516984},
                                    {"x": 0.8377886490672706, "y": 0.2605618833516984},
                                    {"x": 0.8377886490672706, "y": 0.7986938935103378},
                                ]
                            }
                        ],
                        "type": "rectangle",
                        "children": {},
                    }
                ]
            }
        }

        return [
            {
                "latestLabel": {
                    "jsonResponse": job_object_detection,
                    "author": {"firstname": "Jean-Pierre", "lastname": "Dupont"},
                },
                "id": "car_1",
                "externalId": "car_1",
                "content": "https://storage.googleapis.com/label-public-staging/car/car_1.jpg",
                "jsonContent": "",
            }
        ]
    else:
        return [
            {"id": "asset1", "externalId": "asset1"},
            {"id": "asset2", "externalId": "asset2"},
            {"id": "asset3", "externalId": "asset3"},
            {"id": "asset4", "externalId": "asset4"},
            {"id": "asset5", "externalId": "asset5"},
            {"id": "asset6", "externalId": "asset6"},
        ]
