import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from queue_worker import ReleaseRequest, release_plan


def test_release_plan_rejects_empty_image_id_before_publish():
    request = ReleaseRequest("spring-checkout", ("img_101", ""), "storefront-image-jobs")

    assert release_plan(request) == []


def test_release_plan_makes_one_message_per_valid_image():
    request = ReleaseRequest("spring-checkout", ("img_101", "img_102"), "storefront-image-jobs")

    assert release_plan(request) == [
        {"release": "spring-checkout", "image_id": "img_101"},
        {"release": "spring-checkout", "image_id": "img_102"},
    ]
